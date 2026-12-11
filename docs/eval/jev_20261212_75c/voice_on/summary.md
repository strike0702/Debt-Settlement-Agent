# Voice harness: pipecat-ui (inject audio)

Run 2026-12-12 03:32. Times are ms from the end of the rep's clip unless noted.

| metric | value |
|---|---|
| reply_turns | 13 |
| replied | 13 |
| first_audio_p50_ms | 1832 |
| first_audio_p95_ms | 3121 |
| any_audio_p50_ms | 1832 |
| first_sound_p50_ms | 1380 |
| first_sound_p95_ms | 2237 |
| eot_p50_ms | 607 |
| eager_eot_p50_ms | 400 |
| final_p50_ms | 607 |
| wer_mean | 0.00 |
| number_recall | 1.00 |
| numbers | 12/12 |
| first_word_lost | 0 |
| lines_scored | 15 |
| split_turns | 0 |
| phantom_finals | 0 |
| false_barges | 0 |
| backchannels_barged | 0/3 |
| backchannels_paused | 0/3 |
| interrupts_over_agent | 2/2 |
| interrupts_barged | 2/2 |
| barge_stop_p50_ms | 1172 |
| barge_stop_max_ms | 1491 |

## Turns

| call | line | kind | eot | final | reply | tts byte | first sound | first audio | any audio | barged | stop | numbers | WER | heard |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| numbers_easy#1 | a01_mmhm | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_easy#1 | a02_terms | reply | 948 | 949 | 2086 | 1942 | 2280 | 2790 | 2790 | – | – | 2/2 | 0.00 | Sure, we can take up to eight monthly payments, at least one hundred t |
| numbers_easy#1 | a03_correct | reply | 414 | 414 | 415 | 709 | 854 | 854 | 854 | – | – | 0/0 | 0.00 | Correct. |
| numbers_easy#1 | a04_pause | reply | 352 | 352 | 673 | 970 | 1323 | 1323 | 1323 | – | – | 1/1 | 0.00 | We're looking for forty five percent of the balance. |
| numbers_easy#1 | a05_interrupt | interrupt | – | – | – | – | – | – | – | True | 1491 | 1/1 | 0.00 | Hold on. Hold on. That is too low. I could do forty two percent. |
| numbers_easy#1 | a06_date | reply | 876 | 877 | 1664 | 1887 | 2209 | 2819 | 2819 | – | – | 1/1 | 0.00 | The first payment would be on November fifteenth. |
| numbers_easy#1 | a07_yes | reply | 454 | 454 | 742 | 1027 | 1344 | 1344 | 1344 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| numbers_easy#1 | a08_bye | reply | 572 | 572 | 2266 | 1282 | 1380 | 2720 | 2720 | – | – | 0/0 | 0.00 | No, that's everything, thanks. |
| numbers_haggle#1 | b01_okay | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_haggle#1 | b02_terms | reply | 1078 | 1079 | 3121 | 1794 | 1904 | 3573 | 3573 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred dollars |
| numbers_haggle#1 | b03_correct | reply | 607 | 607 | 611 | 619 | 722 | 722 | 722 | – | – | 0/0 | 0.00 | Correct. |
| numbers_haggle#1 | b04_seventy | reply | 965 | 965 | 968 | 1269 | 1452 | 1452 | 1452 | – | – | 1/1 | 0.00 | We're looking for seventy percent of the balance. |
| numbers_haggle#1 | b05_interrupt | interrupt | – | – | – | – | – | – | – | True | 854 | 1/1 | 0.00 | Wait wait. We can't move on that. still seventy percent. |
| numbers_haggle#1 | b06_pause | reply | 920 | 921 | 1202 | 1499 | 1832 | 1832 | 1832 | – | – | 1/1 | 0.00 | Sixty five percent is the lowest we can go. |
| numbers_haggle#1 | b07_right | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_haggle#1 | b08_date | reply | 379 | 379 | 1967 | 1083 | 1195 | 2445 | 2445 | – | – | 2/2 | 0.00 | Can the first payment be on December first twenty twenty six |
| numbers_haggle#1 | b09_yes | reply | 438 | 438 | 712 | 1007 | 1189 | 1189 | 1189 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| numbers_haggle#1 | b10_bye | reply | 807 | 808 | 1787 | 1516 | 1623 | 1901 | 1901 | – | – | 0/0 | 0.00 | No, that's everything, thanks. |
