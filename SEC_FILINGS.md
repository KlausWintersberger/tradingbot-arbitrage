# ETF returns from original public SEC filings

The source supplement contains 30 fund-reported monthly NAV total returns for July, August and September 2026. Each number came from Item B.5.a of a Form NPORT-P published on November 25, 2026. The nine sector funds share CIK 1064641. SEC series and share-class IDs identify each fund. SPY reports separately under CIK 884394 with one monthly return record and a blank class ID. For all ten we checked the form, official accession, reported period, filing date, share class where available, and the three consecutive return fields. These returns measure fund performance including distributions. They were unavailable as inputs to any decision in their reported quarter. They provide neither share prices nor trade fills.

| Fund | Accession | Filed and accepted November 25, 2026 (ET) | July | August | September |
| --- | --- | --- | ---: | ---: | ---: |
| SPY | [0001410368-26-123764](https://www.sec.gov/Archives/edgar/data/884394/000141036826123764/xslFormNPORT-P_X01/primary_doc.xml) | 12:49:45 | -0.07% | 2.71% | -0.35% |
| XLB | [0001410368-26-123565](https://www.sec.gov/Archives/edgar/data/1064641/000141036826123565/xslFormNPORT-P_X01/primary_doc.xml) | 12:24:52 | -0.91% | 4.56% | -7.20% |
| XLE | [0001410368-26-123542](https://www.sec.gov/Archives/edgar/data/1064641/000141036826123542/xslFormNPORT-P_X01/primary_doc.xml) | 12:22:14 | 11.96% | 7.38% | -3.29% |
| XLF | [0001410368-26-123677](https://www.sec.gov/Archives/edgar/data/1064641/000141036826123677/xslFormNPORT-P_X01/primary_doc.xml) | 12:38:22 | 6.15% | 1.33% | -7.16% |
| XLI | [0001410368-26-123680](https://www.sec.gov/Archives/edgar/data/1064641/000141036826123680/xslFormNPORT-P_X01/primary_doc.xml) | 12:38:32 | -3.02% | -2.56% | -4.42% |
| XLK | [0001410368-26-123626](https://www.sec.gov/Archives/edgar/data/1064641/000141036826123626/xslFormNPORT-P_X01/primary_doc.xml) | 12:32:42 | -8.01% | 6.37% | 5.07% |
| XLP | [0001410368-26-123689](https://www.sec.gov/Archives/edgar/data/1064641/000141036826123689/xslFormNPORT-P_X01/primary_doc.xml) | 12:39:59 | 2.33% | -0.09% | -4.56% |
| XLU | [0001410368-26-123673](https://www.sec.gov/Archives/edgar/data/1064641/000141036826123673/xslFormNPORT-P_X01/primary_doc.xml) | 12:37:19 | -2.24% | -4.77% | -5.89% |
| XLV | [0001410368-26-123754](https://www.sec.gov/Archives/edgar/data/1064641/000141036826123754/xslFormNPORT-P_X01/primary_doc.xml) | 12:48:34 | 2.39% | 4.89% | -0.90% |
| XLY | [0001410368-26-123524](https://www.sec.gov/Archives/edgar/data/1064641/000141036826123524/xslFormNPORT-P_X01/primary_doc.xml) | 12:20:23 | -1.07% | 0.48% | -6.45% |

The table reports percent. In `etf_filings_2026q3.csv` the same values are decimal returns. For instance, a 2.71% monthly return is 0.0271. The official EDGAR index for each row is in the same accession directory as the source form. It uses the accession with hyphens followed by `-index.htm`. The index reports EDGAR's Eastern acceptance time and the date of filing. On this date New York observed UTC−05:00. All ten funds reported September 30 period end. SPY's filing continued to use CIK 884394 after its name changed. [SPY filing details](https://www.sec.gov/Archives/edgar/data/884394/000141036826123764/0001410368-26-123764-index.htm) · [SEC sector series and classes](https://www.sec.gov/Archives/edgar/data/1064641/000119312526269239/0001193125-26-269239-index.htm)

## Chronology and independent checks

The SEC data dictionary labels the three fields as the first, second and third months. In these two fund families, Month 1 begins the three-month period and Month 3 ends it. The checks below compare the SEC NAV returns with independently published ETF returns during separately dated months. Differences between exchange price and NAV can explain small differences in magnitude. The 2020 sequences also match the first, second and third values in the acquired archive. Other filers have disclosed reversed reporting in original forms, so this convention warrants a new check before expanding the universe. [SEC dictionary](https://www.sec.gov/files/nport_readme.pdf) · [Example of a separate filer reporting an ordering correction](https://www.sec.gov/Archives/edgar/data/277751/000114554924055336/xslFormNPORT-P_X01/primary_doc.xml)

| Fund | Calendar months | SEC NAV returns, percent | Independent ETF returns, percent |
| --- | --- | --- | --- |
| SPY | January–March 2020 | −0.05, −8.21, −12.26 | −0.04, −7.92, −12.46 |
| XLF | April–June 2020 | +9.54, +2.70, −0.32 | +9.46, +2.72, −0.52 |

The independent series is Table 2 in Bryant University's Archway Investment Fund 2020 annual report. Use it as an orientation and magnitude check. EDGAR remains the NAV source for the experiment. [SPY original filing](https://www.sec.gov/Archives/edgar/data/884394/000175272420111515/xslFormNPORT-P_X01/primary_doc.xml) · [XLF original filing](https://www.sec.gov/Archives/edgar/data/1064641/000175272420177268/xslFormNPORT-P_X01/primary_doc.xml) · [Bryant University, Table 2](https://aif.bryant.edu/wp-content/uploads/2021/05/2020-AIF_Report_FINAL_spreads.pdf)

Two more original filings verified the three October–December 2025 monthly values per fund in the archive. XLK reported +6.58%, −4.77%, +0.73% and XLE reported −1.39%, +2.68%, −0.30%. The four original-file checks together cover 12 independently reconciled values. [XLK original filing](https://www.sec.gov/Archives/edgar/data/1064641/000141036826020063/xslFormNPORT-P_X01/primary_doc.xml) · [XLE original filing](https://www.sec.gov/Archives/edgar/data/1064641/000141036826019987/xslFormNPORT-P_X01/primary_doc.xml)

## Reproduction from an authorized connection

The bounded original-filing reader needs Python 3.11+ and uses the standard library. From the repository root, this requests the relevant two registrant indexes and their public NPORT-P and NPORT-P/A forms filed in late November. At most 100 filing requests can qualify for the example. The complete universe at the two CIKs includes additional series, which the reader filters by official series ID. Keep the output outside source control.

```powershell
py -m unittest -v test_nport_filings
py nport_filings.py --first-filed 2026-11-24 --last-filed 2026-11-26 --cap 100 --out exports/original-nport
```

The reader saves per-accession metadata in compressed JSON and emits `etf_vintages.csv` and `etf_monthly.csv`. For a fixed date window a restart reuses the cached filing extracts. The second CSV keeps the earliest filed record for each fund and month. Check exclusions and filer amendments in the full vintage table before analysis. The file-date availability convention is conservative at daily resolution. It preserves the original acceptance timestamp separately when provided by the submissions API. It never treats a fiscal year-end as a monthly observation date.

The nine shared CSV columns are month (YYYYMM), ticker, monthly decimal return, public filing date, SEC accession, original XML URL, period of report, filing type and class ID. The original-filings CLI also exports the acceptance timestamp, SHA-256 digest and length of the examined XML prefix. These last two fields describe just the bytes consumed through the chunk containing the end of the monthly-return container. The complete holdings XML can be much larger. Local metadata caches preserve extracts; a reader can re-download an original SEC document to audit the digest. The reader pauses between requests, uses a declared project contact, stops on HTTP 403, and bounds each XML prefix to 256 KiB. The automated hosted SEC route returned HTTP 403. The historical extraction used the independently published data archive documented in FUND_ACCESS.md. The ten newer original forms above were independently available for review through public EDGAR filing links. No hosted original-filing campaign has been enabled. [SEC programmatic access](https://www.sec.gov/search-filings/edgar-search-assistance/accessing-edgar-data) · [SEC EDGAR content reuse](https://www.sec.gov/about/webmaster-frequently-asked-questions) · [SEC N-PORT dataset](https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets)

## October and nominal-price limitations

Schwab's October 31 SPY report rounded the ETF's one-month NAV and market returns to −0.9%. The Arizona Public Safety Personnel Retirement System's November committee packet shows selected October sector returns. Those public observations corroborate market activity through October. Their rounding, selected coverage, publication timing and source terms prevent using them to complete this experiment's ten-fund October 2026 NAV panel. No October return from these secondary reports enters the backtest. [October SPY fund report](https://www.schwab.wallst.com/cgi-bin/upload.dll/file.pdf?z168f7c0az3ce082f491934563842e8a95a63d6b3a=) · [Arizona investment committee packet](https://www.psprs.com/wp-content/uploads/2026/11/11-12-2026-Investment-Committee-Meeting-Materials.pdf)

The sponsor also publishes monthly NAV performance on its own product pages. Its US terms address personal or limited internal copying and restrict redistribution of database information. We did not identify permission to republish an issuer-derived dataset in this public repository. A future SEC N-PORT for the quarter ending December 2026 would provide an independently reproducible source for October once filed. [Issuer fund performance](https://www.ssga.com/us/en/intermediary/etfs/state-street-financial-select-sector-spdr-etf-xlf) · [US terms](https://www.ssga.com/us/en/footer/terms-and-conditions)

Some EDGAR securities prospectuses reproduce quarter-end marks. A Morgan Stanley filing supplies XLF quarter-end closes over 2016–2020 and attributes them to Bloomberg without issuer verification. A third-party fund's N-PORT holding gives a reported value and balance. A value per share can be a valuation at a fund-specific cutoff, and available fiscal quarters, adjustments and share units vary. Verifying whole-share performance requires contemporaneous monthly exchange closes, share units and corporate actions for every fund. The available filings supply only part of that evidence. [XLF example, “Historical Information”](https://www.sec.gov/Archives/edgar/data/895421/000183988221004575/ms1090_424b2-03049.htm)

The sponsor announced 2-for-1 splits for XLB, XLE, XLK, XLU and XLY, with post-split trading beginning December 5, 2025. Using a back-adjusted share price to decide how many whole shares a small investor could buy in November 2025 would misstate historical purchasing power. A validated execution series needs the as-traded share price and the contemporaneous share-count adjustment. [State Street announcement](https://investors.statestreet.com/investor-news-events/press-releases/news-details/2025/State-Street-Investment-Management-Announces-Share-Splits-for-Five-Select-Sector-SPDR-ETFs/default.aspx)

