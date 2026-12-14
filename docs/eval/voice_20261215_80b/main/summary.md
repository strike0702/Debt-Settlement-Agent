# Voice harness: pipecat-ui (inject audio)

Run 2026-12-15 00:11. Times are ms from the end of the rep's clip unless noted.

| metric | value |
|---|---|
| reply_turns | 27 |
| replied | 21 |
| first_audio_p50_ms | 2087 |
| first_audio_p95_ms | 2777 |
| any_audio_p50_ms | 2087 |
| first_sound_p50_ms | 1535 |
| first_sound_p95_ms | 2378 |
| eot_p50_ms | 725 |
| eager_eot_p50_ms | 465 |
| final_p50_ms | 726 |
| wer_mean | 0.25 |
| number_recall | 0.80 |
| numbers | 16/20 |
| first_word_lost | 7 |
| lines_scored | 29 |
| split_turns | 0 |
| phantom_finals | 1 |
| false_barges | 0 |
| backchannels_barged | 0/3 |
| backchannels_paused | 0/3 |
| interrupts_over_agent | 2/2 |
| interrupts_barged | 2/2 |
| barge_stop_p50_ms | 979 |
| barge_stop_max_ms | 1064 |
| eager_started | 25 |
| eager_used | 18 |
| eager_merged | 1 |
| eager_withdrawn | 6 |
| eager_withdrawn_why | not recorded 6 |
| turns_resumed | 9 |
| acks_played | 14 |

## Turns

| call | line | kind | eot | final | reply | tts byte | first sound | first audio | any audio | barged | stop | numbers | WER | heard |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| numbers_easy#1 | a01_mmhm | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_easy#1 | a02_terms | reply | 944 | 944 | 1872 | 1944 | 2062 | 2520 | 2520 | – | – | 2/2 | 0.00 | Sure, we can take up to eight monthly payments, at least one hundred t |
| numbers_easy#1 | a03_correct | reply | 434 | 434 | 437 | 698 | 841 | 841 | 841 | – | – | 0/0 | 0.00 | Correct. |
| numbers_easy#1 | a04_pause | reply | 375 | 375 | 1221 | 1342 | 1488 | 2087 | 2087 | – | – | 1/1 | 0.00 | We're looking for forty five percent of the balance. |
| numbers_easy#1 | a05_interrupt | interrupt | – | – | – | – | – | – | – | True | 1064 | 1/1 | 0.00 | Hold on. Hold on. That is too low. I could do forty two percent. |
| numbers_easy#1 | a06_date | reply | 800 | 800 | 1468 | 1758 | 1880 | 1880 | 1880 | – | – | 1/1 | 0.00 | The first payment would be on November fifteenth. |
| numbers_easy#1 | a07_yes | reply | 422 | 422 | 1280 | 1130 | 1236 | 1786 | 1786 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| numbers_easy#1 | a08_bye | reply | 649 | 650 | 1864 | 1357 | 1462 | 2281 | 2281 | – | – | 0/0 | 0.20 | No, it's everything, thanks. |
| numbers_haggle#1 | b01_okay | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_haggle#1 | b02_terms | reply | 973 | 973 | 1705 | 1679 | 1783 | 2452 | 2452 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred dollars |
| numbers_haggle#1 | b03_correct | reply | 725 | 726 | 728 | 738 | 859 | 859 | 859 | – | – | 0/0 | 0.00 | Correct. |
| numbers_haggle#1 | b04_seventy | reply | 967 | 968 | 1383 | 1756 | 1899 | 1899 | 1899 | – | – | 1/1 | 0.00 | We're looking for seventy percent of the balance. |
| numbers_haggle#1 | b05_interrupt | interrupt | – | – | – | – | – | – | – | True | 894 | 1/1 | 0.00 | Wait. Wait. We can't move on that. still seventy percent. |
| numbers_haggle#1 | b06_pause | reply | 1188 | 1188 | 2208 | 1898 | 2012 | 2753 | 2753 | – | – | 1/1 | 0.00 | Sixty five percent is the lowest we can go. |
| numbers_haggle#1 | b07_right | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_haggle#1 | b08_date | reply | 462 | 462 | 1943 | 1166 | 1276 | 2676 | 2676 | – | – | 2/2 | 0.00 | Can the first payment be on December first twenty twenty six |
| numbers_haggle#1 | b09_yes | reply | 479 | 480 | 2377 | 1192 | 1298 | 3129 | 3129 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| numbers_haggle#1 | b10_bye | reply | 629 | 629 | 1465 | 1333 | 1455 | 1725 | 1725 | – | – | 0/0 | 0.00 | No, that's everything, thanks. |
| resume#1 | c01_terms | reply | 1251 | 1251 | 1898 | 2208 | 2545 | 2545 | 2545 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred and twe |
| resume#1 | c02_same | reply | 825 | 825 | 1646 | 1534 | 1640 | 2230 | 2230 | – | – | 0/0 | 0.00 | Yes. All the same amount. |
| resume#1 | c03_correct | reply | 620 | 621 | 1424 | 1329 | 1457 | 1965 | 1965 | – | – | 0/0 | 0.00 | Correct. |
| resume#1 | c04_options | reply | 792 | 792 | 2072 | 1498 | 1607 | 2777 | 2777 | – | – | 0/0 | 0.00 | Can I list the various options? |
| resume#1 | c05_price | reply | – | – | – | – | – | – | – | – | – | 0/1 | 1.00 | – |
| resume#1 | c06_date | reply | – | – | – | – | – | – | – | – | – | 0/1 | 1.00 | – |
| resume#1 | c07_yes | reply | – | – | – | – | – | – | – | – | – | 0/0 | 1.00 | – |
| resume#2 | c01_terms | reply | 1213 | 1213 | 1796 | 2062 | 2378 | 2378 | 2378 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred and twe |
| resume#2 | c02_same | reply | -8.00 | -7.90 | 715 | 702 | 874 | 1117 | 1117 | – | – | 0/0 | 0.00 | Yes. All the same amount. |
| resume#2 | c03_correct | reply | 677 | 677 | 1642 | 1384 | 1535 | 2046 | 2046 | – | – | 0/0 | 1.00 | Current. |
| resume#2 | c04_options | reply | 850 | 850 | 1442 | 1447 | 1618 | 1618 | 1618 | – | – | 0/0 | 0.00 | Can I list the various options? |
| resume#2 | c05_price | reply | – | – | – | – | – | – | – | – | – | 0/1 | 1.00 | – |
| resume#2 | c06_date | reply | – | – | – | – | – | – | – | – | – | 0/1 | 1.00 | – |
| resume#2 | c07_yes | reply | – | – | – | – | – | – | – | – | – | 0/0 | 1.00 | – |

## Phantom rep lines

- resume#2: 'Current.'

## Driver notes

- resume#1: c06_date: agent did not finish a turn before this line
- resume#1: c07_yes: agent did not finish a turn before this line
- resume#2: c06_date: agent did not finish a turn before this line
- resume#2: c07_yes: agent did not finish a turn before this line
