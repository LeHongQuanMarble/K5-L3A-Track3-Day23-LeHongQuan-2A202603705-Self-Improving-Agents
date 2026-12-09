# Edge-case rules for chunk, dedupe, moving_average

Visible tests pass but hidden edge cases fail, so check these before answering.

## chunk
- Empty input (empty list, string, or iterable) must return [] and must not raise or return [[]].
- Validate size only as the issue states. Keep the final partial chunk. Do not pad it.

## dedupe
- Preserve first-occurrence order. Never use set() alone to dedupe, and never sort.
- Use a seen-set for membership and append to the result in input order.
- If the function has a key argument, compare by key but keep the first original item.

## moving_average
- Window larger than the length of the data returns []. Window equal to the length returns exactly one value.
- Emit only full windows. Do not emit partial windows at the start.
- A window of 0 or less raises ValueError if the issue implies validation. Otherwise keep the existing behavior.
- Use a sliding sum or slice of exactly `window` items. Watch for off-by-one in range(len(xs) - window + 1).

Before finalizing, mentally run the function on: empty input, a single element, all duplicates, and window == len and window > len.
