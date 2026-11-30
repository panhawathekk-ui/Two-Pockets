# Bug log

| # | What went wrong | Cause | Fix | Test that guards it |
|---|---|---|---|---|
| 1 | The change result showed "Could not reach the server" for every bill. | The server returned a 500 error: `format_money` called `.quantize()` on a plain `int` (riel change is an int), and `int` has no `quantize`. | `round_money` now converts any number to `Decimal` first. The JavaScript now tells "server error" apart from "server not running". | `test_format_money_and_rate`, `test_fragments_render` |
| 2 | Dates would crash on Windows. | `strftime("%-d")` (day without a leading zero) only works on Linux and macOS. | Build the date string by hand with `dt.day`. | Runs on every page load |
| 3 | Times could show in the wrong zone. `zoneinfo` needs the extra `tzdata` package on Windows. | Missing time zone data on Windows. | Use a fixed UTC+7 offset. Cambodia has no daylight saving time. | |
| 4 | The "In" label in the change form sat lower than "Price". | Native `<select>` boxes are shorter than text inputs, and the row aligns to the bottom. | Give inputs and selects the same fixed height. | Checked in the browser |
| 5 | When offline, the first page load took about 12 seconds, and so would every later one. | Each request waited for two live sources to time out. | After all live sources fail, reuse the fallback for five minutes before retrying. | `test_offline_does_not_retry_every_request` |
| 6 | Rounding riel change could show "4,000 riel" instead of one more dollar. | 3,980 riel rounds up to 4,000, which equals the shop rate. | If the rounded riel reaches the shop rate, carry it into one more dollar. | `test_rounding_carries_into_a_dollar` |
| 7 | One troy ounce of gold came out as $3,999.999... instead of $4,000. | The code divided by 31.1034768 g first (price per gram) and then multiplied back, and that division can't be exact. | Multiply everything first and divide once at the end. | `test_one_ounce_is_the_spot_price` |
| 8 | On a Mac, opening the site showed "Access to 127.0.0.1 was denied, HTTP 403". | macOS AirPlay Receiver uses port 5000, so it answered instead of Flask. | The site now runs on port 8000 by default. | Checked on macOS |

Add your own bugs here as you find them while testing.
