# Voice harness: pipecat-ui (inject audio)

Run 2026-12-12 03:28. Times are ms from the end of the rep's clip unless noted.

| metric | value |
|---|---|
| reply_turns | 13 |
| replied | 13 |
| first_audio_p50_ms | 1900 |
| first_audio_p95_ms | 2878 |
| any_audio_p50_ms | 1900 |
| first_sound_p50_ms | 1516 |
| first_sound_p95_ms | 2003 |
| eot_p50_ms | 597 |
| eager_eot_p50_ms | 435 |
| final_p50_ms | 598 |
| wer_mean | 0.01 |
| number_recall | 1.00 |
| numbers | 12/12 |
| first_word_lost | 0 |
| lines_scored | 15 |
| split_turns | 1 |
| phantom_finals | 0 |
| false_barges | 1 |
| backchannels_barged | 0/3 |
| backchannels_paused | 0/3 |
| interrupts_over_agent | 2/2 |
| interrupts_barged | 2/2 |
| barge_stop_p50_ms | 962 |
| barge_stop_max_ms | 1052 |

## Turns

| call | line | kind | eot | final | reply | tts byte | first sound | first audio | any audio | barged | stop | numbers | WER | heard |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| numbers_easy#1 | a01_mmhm | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_easy#1 | a02_terms | reply | 970 | 971 | 1932 | 1982 | 2169 | 2800 | 2800 | – | – | 2/2 | 0.00 | Sure, we can take up to eight monthly payments, at least one hundred t |
| numbers_easy#1 | a03_correct | reply | 476 | 476 | 477 | 795 | 980 | 980 | 980 | – | – | 0/0 | 0.00 | Correct. |
| numbers_easy#1 | a04_pause | reply | 470 | 470 | 1327 | 1481 | 1664 | 2254 | 2254 | – | – | 1/1 | 0.00 | We're looking for forty five percent of the balance. |
| numbers_easy#1 | a05_interrupt | interrupt | – | – | – | – | – | – | – | True | 1052 | 1/1 | 0.00 | Hold on. Hold on. That is too low. I could do forty two percent. |
| numbers_easy#1 | a06_date | reply | 891 | 891 | 1376 | 1687 | 1865 | 1865 | 1865 | – | – | 1/1 | 0.00 | The first payment would be on November fifteenth. |
| numbers_easy#1 | a07_yes | reply | 630 | 630 | 1354 | 1334 | 1444 | 2033 | 2033 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| numbers_easy#1 | a08_bye | reply | 721 | 721 | 2522 | 1428 | 1516 | 2995 | 2995 | – | – | 0/0 | 0.20 | No, it's everything, thanks. |
| numbers_haggle#1 | b01_okay | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_haggle#1 | b02_terms | reply | 862 | 863 | 1852 | 1581 | 1675 | 2325 | 2325 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred dollars |
| numbers_haggle#1 | b03_correct | reply | 597 | 598 | 600 | 609 | 711 | 711 | 711 | – | – | 0/0 | 0.00 | Correct. |
| numbers_haggle#1 | b04_seventy | reply | 899 | 899 | 1433 | 1721 | 1892 | 1892 | 1892 | – | – | 1/1 | 0.00 | We're looking for seventy percent of the balance. |
| numbers_haggle#1 | b05_interrupt | interrupt | – | – | – | – | – | – | – | True | 872 | 1/1 | 0.00 | Wait. Wait. We can't move on that. still seventy percent. |
| numbers_haggle#1 | b06_pause | reply | -594 | -594 | -439 | -154 | 1806 | 1806 | 1806 | – | – | 1/1 | 0.00 | Sixty five percent is The lowest we can go. |
| numbers_haggle#1 | b07_right | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_haggle#1 | b08_date | reply | 410 | 411 | 1287 | 1124 | 1220 | 1719 | 1719 | – | – | 2/2 | 0.00 | Can the first payment be on December first twenty twenty six |
| numbers_haggle#1 | b09_yes | reply | 441 | 442 | 1518 | 1150 | 1245 | 1964 | 1964 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| numbers_haggle#1 | b10_bye | reply | 597 | 597 | 1513 | 1304 | 1400 | 1900 | 1900 | – | – | 0/0 | 0.00 | No, that's everything. Thanks. |

## False barge-ins: 1
