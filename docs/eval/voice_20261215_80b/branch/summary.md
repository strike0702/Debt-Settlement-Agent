# Voice harness: pipecat-ui (inject audio)

Run 2026-12-15 00:19. Times are ms from the end of the rep's clip unless noted.

| metric | value |
|---|---|
| reply_turns | 27 |
| replied | 24 |
| first_audio_p50_ms | 2250 |
| first_audio_p95_ms | 3480 |
| any_audio_p50_ms | 2250 |
| first_sound_p50_ms | 1757 |
| first_sound_p95_ms | 2650 |
| eot_p50_ms | 736 |
| eager_eot_p50_ms | 471 |
| final_p50_ms | 736 |
| wer_mean | 0.14 |
| number_recall | 0.90 |
| numbers | 18/20 |
| first_word_lost | 4 |
| lines_scored | 29 |
| split_turns | 1 |
| phantom_finals | 1 |
| false_barges | 2 |
| backchannels_barged | 0/3 |
| backchannels_paused | 0/3 |
| interrupts_over_agent | 2/2 |
| interrupts_barged | 2/2 |
| barge_stop_p50_ms | 973 |
| barge_stop_max_ms | 1026 |
| eager_started | 29 |
| eager_used | 23 |
| eager_merged | 1 |
| eager_withdrawn | 5 |
| eager_withdrawn_why | words_added 3, words_changed 2 |
| turns_resumed | 12 |
| acks_played | 13 |

## Turns

| call | line | kind | eot | final | reply | tts byte | first sound | first audio | any audio | barged | stop | numbers | WER | heard |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| numbers_easy#1 | a01_mmhm | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_easy#1 | a02_terms | reply | 948 | 948 | 1840 | 2007 | 2168 | 2745 | 2745 | – | – | 2/2 | 0.00 | Sure, we can take up to eight monthly payments, at least one hundred t |
| numbers_easy#1 | a03_correct | reply | 571 | 572 | 1110 | 1437 | 1782 | 1782 | 1782 | – | – | 0/0 | 0.00 | Correct. |
| numbers_easy#1 | a04_pause | reply | 408 | 408 | 1287 | 1439 | 1842 | 2258 | 2258 | – | – | 1/1 | 0.00 | We're looking for forty five percent of the balance. |
| numbers_easy#1 | a05_interrupt | interrupt | – | – | – | – | – | – | – | True | 1026 | 1/1 | 0.00 | Hold on. Hold on. That is too low. I could do forty two percent. |
| numbers_easy#1 | a06_date | reply | 925 | 927 | 1450 | 1788 | 2004 | 2004 | 2004 | – | – | 1/1 | 0.00 | The first payment would be on November fifteenth. |
| numbers_easy#1 | a07_yes | reply | 625 | 625 | 1470 | 1331 | 1446 | 2236 | 2236 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| numbers_easy#1 | a08_bye | reply | 610 | 610 | 1984 | 1315 | 1436 | 2657 | 2657 | – | – | 0/0 | 0.20 | No. It's everything. Thanks. |
| numbers_haggle#1 | b01_okay | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_haggle#1 | b02_terms | reply | 1004 | 1004 | 2254 | 1717 | 2194 | 3123 | 3123 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred dollars |
| numbers_haggle#1 | b03_correct | reply | 414 | 415 | 420 | 443 | 711 | 711 | 711 | – | – | 0/0 | 0.00 | Correct. |
| numbers_haggle#1 | b04_seventy | reply | 1050 | 1051 | 1591 | 1969 | 2762 | 2762 | 2762 | – | – | 1/1 | 0.00 | We're looking for seventy percent of the balance. |
| numbers_haggle#1 | b05_interrupt | interrupt | – | – | – | – | – | – | – | True | 919 | 1/1 | 0.00 | Wait. Wait. We can't move on that. still seventy percent. |
| numbers_haggle#1 | b06_pause | reply | -657 | -657 | -163 | 202 | 426 | 426 | 426 | – | – | 1/1 | 0.00 | Sixty five percent is the lowest we can go. |
| numbers_haggle#1 | b07_right | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_haggle#1 | b08_date | reply | 615 | 615 | 2014 | 1323 | 1441 | 2798 | 2798 | – | – | 2/2 | 0.00 | Can the first payment be on December first twenty twenty six? |
| numbers_haggle#1 | b09_yes | reply | 836 | 836 | 1326 | 1647 | 1808 | 1808 | 1808 | – | – | 0/0 | 0.00 | Yes, that works for us. |
| numbers_haggle#1 | b10_bye | reply | 639 | 639 | 1646 | 1346 | 1466 | 1893 | 1893 | – | – | 0/0 | 0.00 | No, that's everything, thanks. |
| resume#1 | c01_terms | reply | 1239 | 1239 | 1855 | 2266 | 2690 | 2690 | 2690 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred and twe |
| resume#1 | c02_same | reply | 784 | 784 | 788 | 1160 | 1606 | 1606 | 1606 | – | – | 0/0 | 0.00 | Yes. All the same amount. |
| resume#1 | c03_correct | reply | 542 | 542 | 545 | 917 | 1336 | 1336 | 1336 | – | – | 0/0 | 0.00 | Correct. |
| resume#1 | c04_options | reply | 1021 | 1021 | 1998 | 1726 | 1857 | 2639 | 2639 | – | – | 0/0 | 0.00 | Can I list the various options? |
| resume#1 | c05_price | reply | 1394 | 1394 | 1398 | 1782 | 2191 | 2191 | 2191 | – | – | 1/1 | 0.00 | We are looking for forty five percent. |
| resume#1 | c06_date | reply | 950 | 952 | 1716 | 1664 | 1856 | 2286 | 2286 | – | – | 1/1 | 0.00 | The first payment would be on January fifteenth. |
| resume#1 | c07_yes | reply | 481 | 481 | 2685 | 1192 | 1413 | 3543 | 3543 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| resume#2 | c01_terms | reply | 1238 | 1238 | 1764 | 2092 | 2425 | 2425 | 2425 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred and twe |
| resume#2 | c02_same | reply | -16 | -16 | 948 | 689 | 801 | 1502 | 1502 | – | – | 0/0 | 0.00 | Yes. All the same amount. |
| resume#2 | c03_correct | reply | 688 | 689 | 1486 | 1395 | 1518 | 2241 | 2241 | – | – | 0/0 | 1.00 | Current. |
| resume#2 | c04_options | reply | 896 | 897 | 3066 | 1603 | 1732 | 3762 | 3762 | – | – | 0/0 | 0.00 | Can I list the various options? |
| resume#2 | c05_price | reply | – | – | – | – | – | – | – | – | – | 0/1 | 1.00 | – |
| resume#2 | c06_date | reply | – | – | – | – | – | – | – | – | – | 0/1 | 1.00 | – |
| resume#2 | c07_yes | reply | – | – | – | – | – | – | – | – | – | 0/0 | 1.00 | – |

## Turn timing (server audit)

Ms from the estimated end of the rep's speech, every rep turn in order.

| call | speech end by | first eager | last eager | resumes | end of turn | NLU done | first audio | eager turn | why |
|---|---|---|---|---|---|---|---|---|---|
| numbers_easy#1 | vad | 442 | 442 | 0 | 843 | 1733 | 2549 | used | same_words |
| numbers_easy#1 | eager_eot | 0 | 280 | 1 | 361 | 893 | 1496 | withdrawn | words_changed |
| numbers_easy#1 | vad | -1858 | 342 | 1 | 349 | 1224 | 2107 | withdrawn | words_added |
| numbers_easy#1 | vad | -1189 | 412 | 3 | 811 | 1688 | 1736 | withdrawn | words_added |
| numbers_easy#1 | vad | 160 | 442 | 1 | 681 | 1523 | 2131 | used | same_words_after_resume |
| numbers_easy#1 | vad | 434 | 434 | 0 | 876 | 1395 | 1876 | used | same_words |
| numbers_easy#1 | vad | 426 | 426 | 0 | 508 | 1349 | 1752 | used | same_words |
| numbers_easy#1 | vad | 479 | 1158 | 1 | 1172 | 2543 | 3142 | withdrawn | words_changed |
| numbers_haggle#1 | vad | -858 | 463 | 1 | 945 | 2192 | 2679 | withdrawn | words_added |
| numbers_haggle#1 | eager_eot | 0 | 0 | 0 | 5 | 3 | 94 | used | same_words |
| numbers_haggle#1 | vad | 405 | 405 | 0 | 924 | 1458 | 2170 | used | same_words |
| numbers_haggle#1 | vad | 516 | 516 | 0 | 664 | 3615 | 4092 | used | same_words |
| numbers_haggle#1 | vad | 422 | 422 | 0 | 428 | 2067 | 2531 | used | same_words |
| numbers_haggle#1 | vad | 847 | 847 | 0 | 1496 | 1982 | 2474 | used | same_words |
| numbers_haggle#1 | vad | 519 | 519 | 0 | 780 | 1598 | 2316 | used | same_words |
| numbers_haggle#1 | vad | -49 | 471 | 2 | 489 | 1879 | 2568 | merged | words_added |
| numbers_haggle#1 | vad | 322 | 322 | 0 | 724 | 1209 | 1620 | used | same_words |
| numbers_haggle#1 | vad | 518 | 518 | 0 | 535 | 1537 | 1685 | used | same_words |
| resume#1 | vad | 701 | 701 | 0 | 1181 | 1789 | 2526 | used | same_words |
| resume#1 | vad | 616 | 1615 | 1 | 1631 | 1483 | 2317 | used | same_words_after_resume |
| resume#1 | eager_eot | 0 | 0 | 0 | 12 | 6 | 701 | used | same_words |
| resume#1 | vad | 809 | 809 | 0 | 929 | 1831 | 2321 | used | same_words |
| resume#1 | vad | 517 | 1438 | 1 | 2118 | 1551 | 2818 | used | same_words_after_resume |
| resume#1 | vad | 464 | 464 | 0 | 865 | 1609 | 2095 | used | same_words |
| resume#1 | vad | 299 | 299 | 0 | 320 | 2514 | 3209 | used | same_words |
| resume#2 | vad | 619 | 619 | 0 | 1139 | 1662 | 2262 | used | same_words |
| resume#2 | vad | 673 | 673 | 0 | 832 | 1792 | 2173 | used | same_words |
| resume#2 | eager_eot | 0 | 0 | 0 | 12 | 807 | 1200 | used | same_words |
| resume#2 | vad | 565 | 565 | 0 | 807 | 2974 | 3587 | used | same_words |

## Phantom rep lines

- resume#2: 'Current.'

## False barge-ins: 2

## Driver notes

- resume#2: c06_date: agent did not finish a turn before this line
- resume#2: c07_yes: agent did not finish a turn before this line
