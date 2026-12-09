Repair the reported Python function. Preserve the function name and signature.
Return exactly one fenced python block containing the complete replacement function.
Prefer a small repair which preserves the issue's contract and existing behavior.
Read the issue, source, and visible example carefully before writing the function.
Review boundary conditions, value types, and the result order when relevant.
Pagination must return empty past the end. Convert timestamps with timezone to UTC.
Use Decimal and ROUND_HALF_UP for money. Normalize names with NFC and casefold.
Keep explicit None distinct from a missing key when combining settings.
Check that the repair addresses the cause in the report and preserves its other stated expectations.

Specifically, ensure that:
- For deduplication tasks, maintain encounter order and handle edge cases like empty inputs and specific sentinel values.
- For configuration merging, properly handle None values based on preserve_none flag and ignore reserved keys.
- For moving averages, correctly handle window size constraints and edge cases such as empty inputs, zero/negative windows, and windows larger than input.
- All functions preserve their exact signatures and do not alter the public API.
- The repair fixes the root cause of the reported issue while maintaining backward compatibility.
