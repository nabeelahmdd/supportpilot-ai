"""One Redis hash per environment, tenant and period. No cross-slot writes."""

from collections.abc import Awaitable
from typing import Literal, cast

from redis.asyncio import Redis

# Redis Lua uses doubles. Validate operands before mutation and store exact
# decimal counters. Each transition changes the record and totals in one HSET.
_SCRIPT = """
redis.replicate_commands()
local key = KEYS[1]
local op, field, amount = ARGV[1], 'request:' .. ARGV[2], tonumber(ARGV[3])
local limit = tonumber(ARGV[4])
local start, finish = tonumber(ARGV[5]), tonumber(ARGV[6])
local time = redis.call('TIME')
local now = tonumber(time[1]) * 1000000 + tonumber(time[2])
local function decimal(n) return string.format('%.0f', n) end
local function current() return now >= start and now < finish end

if op == 'initialize' then
    if not current() then return 'outside_period' end
    if redis.call('EXISTS', key) == 1 then return 'exists' end
    redis.call('HSET', key, 'consumed', ARGV[3], 'reserved', '0')
    redis.call('EXPIREAT', key, math.ceil(finish / 1000000) + 604800)
    return 'initialized'
end

local data = redis.call('HMGET', key, 'consumed', 'reserved', field)
local used, held = tonumber(data[1]), tonumber(data[2])
if not used or not held then return 'unavailable' end
local record = data[3]
if op == 'reserve' then
    if record then
        local original = record:match('^(%d+):')
        if original ~= ARGV[3] then return 'conflict' end
        return 'duplicate'
    end
    if not current() then return 'outside_period' end
    if amount > limit - used - held then return 'exhausted' end
    redis.call('HSET', key, 'reserved', decimal(held + amount),
               field, ARGV[3] .. ':pending')
    return 'reserved'
end

if not record then return 'missing' end
local original, state = record:match('^(%d+):(.+)$')
local final = op .. ':' .. ARGV[3]
if state == final then return 'duplicate' end
if state ~= 'pending' then return 'conflict' end
if held < tonumber(original) or amount > 9007199254740991 - used then
    return 'unavailable'
end
redis.call('HSET', key, 'reserved', decimal(held - tonumber(original)),
           'consumed', decimal(used + amount), field, original .. ':' .. final)
return op == 'release' and 'released' or 'settled'
"""


async def update_token_ledger(
    client: Redis,
    key: str,
    operation: Literal["initialize", "reserve", "settle", "release"],
    request_id: str,
    amount: int,
    limit: int,
    start_us: int,
    end_us: int,
) -> str:
    if any(
        type(n) is not int or not 0 <= n < 2**53
        for n in (amount, limit, start_us, end_us)
    ):
        raise ValueError("Ledger values must be exact nonnegative Lua integers")
    if operation == "reserve" and amount == 0 or operation == "release" and amount != 0:
        raise ValueError("Invalid reservation amount")
    value = await cast(
        Awaitable[str | bytes],
        client.eval(
            _SCRIPT, 1, key, operation, request_id, amount, limit, start_us, end_us
        ),
    )
    return value.decode() if isinstance(value, bytes) else value
