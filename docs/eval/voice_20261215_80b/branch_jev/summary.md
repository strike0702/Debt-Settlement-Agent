# Voice harness: pipecat-ui (inject audio)

Run 2026-12-15 00:27. Times are ms from the end of the rep's clip unless noted.

| metric | value |
|---|---|
| reply_turns | 27 |
| replied | 27 |
| first_audio_p50_ms | 1499 |
| first_audio_p95_ms | 2559 |
| any_audio_p50_ms | 1499 |
| first_sound_p50_ms | 1458 |
| first_sound_p95_ms | 2430 |
| eot_p50_ms | 744 |
| eager_eot_p50_ms | 388 |
| final_p50_ms | 744 |
| wer_mean | 0.01 |
| number_recall | 1.00 |
| numbers | 20/20 |
| first_word_lost | 0 |
| lines_scored | 29 |
| split_turns | 1 |
| phantom_finals | 0 |
| false_barges | 1 |
| backchannels_barged | 0/3 |
| backchannels_paused | 0/3 |
| interrupts_over_agent | 2/2 |
| interrupts_barged | 2/2 |
| barge_stop_p50_ms | 842 |
| barge_stop_max_ms | 845 |
| eager_started | 31 |
| eager_used | 26 |
| eager_merged | 0 |
| eager_withdrawn | 5 |
| eager_withdrawn_why | words_added 5 |
| turns_resumed | 12 |
| acks_played | 5 |

## Turns

| call | line | kind | eot | final | reply | tts byte | first sound | first audio | any audio | barged | stop | numbers | WER | heard |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| numbers_easy#1 | a01_mmhm | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_easy#1 | a02_terms | reply | 837 | 838 | 1975 | 1856 | 1996 | 2549 | 2549 | – | – | 2/2 | 0.00 | Sure, we can take up to eight monthly payments, at least one hundred t |
| numbers_easy#1 | a03_correct | reply | 394 | 394 | 396 | 699 | 1072 | 1072 | 1072 | – | – | 0/0 | 0.00 | Correct. |
| numbers_easy#1 | a04_pause | reply | 385 | 385 | 645 | 966 | 1376 | 1376 | 1376 | – | – | 1/1 | 0.00 | We're looking for forty five percent of the balance. |
| numbers_easy#1 | a05_interrupt | interrupt | – | – | – | – | – | – | – | True | 845 | 1/1 | 0.00 | Hold on. Hold on. That is too low. I could do forty two percent. |
| numbers_easy#1 | a06_date | reply | 818 | 818 | 1445 | 1781 | 2161 | 2161 | 2161 | – | – | 1/1 | 0.00 | The first payment would be on November fifteenth. |
| numbers_easy#1 | a07_yes | reply | 476 | 476 | 702 | 1039 | 1205 | 1205 | 1205 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| numbers_easy#1 | a08_bye | reply | 550 | 550 | 796 | 1126 | 1499 | 1499 | 1499 | – | – | 0/0 | 0.20 | No. It's everything. Thanks. |
| numbers_haggle#1 | b01_okay | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_haggle#1 | b02_terms | reply | 828 | 828 | 1854 | 1537 | 1630 | 2381 | 2381 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred dollars |
| numbers_haggle#1 | b03_correct | reply | 706 | 707 | 710 | 719 | 832 | 832 | 832 | – | – | 0/0 | 0.00 | Correct. |
| numbers_haggle#1 | b04_seventy | reply | 955 | 955 | 962 | 1280 | 1441 | 1441 | 1441 | – | – | 1/1 | 0.00 | We're looking for seventy percent of the balance. |
| numbers_haggle#1 | b05_interrupt | interrupt | – | – | – | – | – | – | – | True | 839 | 1/1 | 0.00 | Wait. Wait. We can't move on that. still seventy percent. |
| numbers_haggle#1 | b06_pause | reply | -639 | -639 | -635 | -311 | 1337 | 1337 | 1337 | – | – | 1/1 | 0.00 | Sixty five percent is the lowest we can go. |
| numbers_haggle#1 | b07_right | backchannel | – | – | – | – | – | – | – | False | – | 0/0 | 1.00 | – |
| numbers_haggle#1 | b08_date | reply | 533 | 533 | 1212 | 1525 | 1885 | 1885 | 1885 | – | – | 2/2 | 0.00 | Can the first payment be on December first twenty twenty six? |
| numbers_haggle#1 | b09_yes | reply | 384 | 385 | 731 | 1038 | 1210 | 1210 | 1210 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| numbers_haggle#1 | b10_bye | reply | 872 | 872 | 1929 | 1936 | 2058 | 2058 | 2058 | – | – | 0/0 | 0.00 | No, that's everything, thanks. |
| resume#1 | c01_terms | reply | 1242 | 1242 | 1880 | 2237 | 2563 | 2563 | 2563 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred and twe |
| resume#1 | c02_same | reply | 63 | 67 | 1073 | 772 | 866 | 1635 | 1635 | – | – | 0/0 | 0.00 | Yes. All the same amount. |
| resume#1 | c03_correct | reply | 744 | 744 | 746 | 1077 | 1458 | 1458 | 1458 | – | – | 0/0 | 0.00 | Correct. |
| resume#1 | c04_options | reply | 943 | 943 | 981 | 1308 | 1556 | 1556 | 1556 | – | – | 0/0 | 0.00 | Can I list the various options? |
| resume#1 | c05_price | reply | 1356 | 1356 | 1364 | 1728 | 1911 | 1911 | 1911 | – | – | 1/1 | 0.00 | We are looking for forty five percent. |
| resume#1 | c06_date | reply | 873 | 873 | 1591 | 1917 | 2142 | 2691 | 2691 | – | – | 1/1 | 0.00 | The first payment would be on January fifteenth. |
| resume#1 | c07_yes | reply | 429 | 429 | 694 | 1035 | 1224 | 1224 | 1224 | – | – | 0/0 | 0.00 | Yes. That works for us. |
| resume#2 | c01_terms | reply | 1236 | 1236 | 1913 | 2236 | 2546 | 2546 | 2546 | – | – | 2/2 | 0.00 | We can take up to eight monthly payments, at least one hundred and twe |
| resume#2 | c02_same | reply | 742 | 742 | 945 | 1275 | 1405 | 1405 | 1405 | – | – | 0/0 | 0.00 | Yes. All the same amount. |
| resume#2 | c03_correct | reply | 566 | 566 | 569 | 575 | 673 | 673 | 673 | – | – | 0/0 | 0.00 | Correct. |
| resume#2 | c04_options | reply | 885 | 886 | 970 | 975 | 1077 | 1077 | 1077 | – | – | 0/0 | 0.00 | Can I list the various options? |
| resume#2 | c05_price | reply | 1042 | 1042 | 1048 | 1377 | 1516 | 1516 | 1516 | – | – | 1/1 | 0.00 | We are looking for forty five percent. |
| resume#2 | c06_date | reply | 1348 | 1349 | 1535 | 1863 | 2041 | 2041 | 2041 | – | – | 1/1 | 0.00 | The first payment would be on January fifteenth. |
| resume#2 | c07_yes | reply | 388 | 388 | 734 | 741 | 822 | 822 | 822 | – | – | 0/0 | 0.00 | Yes. That works for us. |

## Turn timing (server audit)

Ms from the estimated end of the rep's speech, every rep turn in order.

| call | speech end by | first eager | last eager | resumes | end of turn | NLU done | first audio | eager turn | why |
|---|---|---|---|---|---|---|---|---|---|
| numbers_easy#1 | vad | -661 | 521 | 1 | 779 | 1915 | 2400 | withdrawn | words_added |
| numbers_easy#1 | eager_eot | 0 | 0 | 0 | 6 | 2 | 595 | used | same_words |
| numbers_easy#1 | vad | -1928 | 273 | 1 | 277 | 533 | 1158 | withdrawn | words_added |
| numbers_easy#1 | vad | -1369 | 391 | 3 | 793 | 2005 | 2048 | withdrawn | words_added |
| numbers_easy#1 | vad | 152 | 433 | 1 | 513 | 769 | 1190 | – | no_eager_turn |
| numbers_easy#1 | vad | 418 | 418 | 0 | 737 | 1358 | 1990 | used | same_words |
| numbers_easy#1 | vad | 423 | 423 | 0 | 440 | 663 | 1081 | used | same_words |
| numbers_easy#1 | vad | 621 | 1139 | 1 | 1155 | 1397 | 2034 | withdrawn | words_added |
| numbers_haggle#1 | vad | -883 | 437 | 1 | 760 | 1783 | 2136 | withdrawn | words_added |
| numbers_haggle#1 | eager_eot | 0 | 0 | 0 | 321 | 4 | 381 | used | same_words |
| numbers_haggle#1 | vad | 428 | 428 | 0 | 910 | 708 | 1329 | used | same_words |
| numbers_haggle#1 | vad | 444 | 444 | 0 | 524 | 703 | 1315 | used | same_words |
| numbers_haggle#1 | vad | 417 | 417 | 0 | 421 | 1553 | 2178 | used | same_words |
| numbers_haggle#1 | vad | 995 | 995 | 0 | 1516 | 1291 | 1926 | used | same_words |
| numbers_haggle#1 | vad | 397 | 397 | 0 | 717 | 657 | 1148 | used | same_words |
| numbers_haggle#1 | vad | 127 | 407 | 1 | 422 | 1094 | 1706 | used | same_words_after_resume |
| numbers_haggle#1 | vad | 284 | 284 | 0 | 284 | 625 | 1034 | used | same_words |
| numbers_haggle#1 | vad | 600 | 600 | 0 | 721 | 1771 | 1841 | used | same_words |
| resume#1 | vad | 655 | 655 | 0 | 1136 | 1771 | 2388 | used | same_words |
| resume#1 | vad | 605 | 605 | 0 | 927 | 1934 | 2311 | used | same_words |
| resume#1 | eager_eot | 0 | 0 | 0 | 161 | 6 | 765 | used | same_words |
| resume#1 | vad | 621 | 621 | 0 | 862 | 896 | 1356 | used | same_words |
| resume#1 | vad | 470 | 1430 | 1 | 2079 | 738 | 2536 | used | same_words_after_resume |
| resume#1 | vad | 489 | 489 | 0 | 810 | 1518 | 2529 | used | same_words |
| resume#1 | vad | 336 | 336 | 0 | 340 | 597 | 1066 | used | same_words |
| resume#2 | vad | 612 | 612 | 0 | 1135 | 1809 | 2393 | used | same_words |
| resume#2 | vad | 607 | 1527 | 1 | 1608 | 1807 | 2219 | used | same_words_after_resume |
| resume#2 | eager_eot | 0 | 0 | 0 | 7 | 3 | 62 | used | same_words |
| resume#2 | vad | 596 | 596 | 0 | 837 | 917 | 968 | used | same_words |
| resume#2 | vad | 671 | 1514 | 1 | 1760 | 957 | 2182 | used | same_words_after_resume |
| resume#2 | vad | 447 | 447 | 0 | 1277 | 1458 | 1919 | used | same_words |
| resume#2 | vad | 278 | 278 | 0 | 282 | 618 | 670 | used | same_words |

## False barge-ins: 1
