"""Read the SEC's public N-PORT bulk files to recover fund-reported monthly NAV returns."""
import argparse
import csv
from datetime import date, datetime, timezone
from decimal import Decimal
import gzip
import hashlib
from html.parser import HTMLParser
import io
import json
from pathlib import Path
import re
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin, urlsplit
from urllib.request import Request, urlopen
from zipfile import ZipFile

SITE = "https://www.sec.gov/data-research/sec-markets-data/form-n-port-data-sets"
AGENT = "KlausWintersberger research (contact: https://github.com/KlausWintersberger/tradingbot-arbitrage/issues)"
TICKERS = ("XLY","XLP","XLE","XLF","XLV","XLI","XLB","XLK","XLU")
SERIES = {f"S{i:09d}": (t,f"C{j:09d}") for i,j,t in zip(range(6408,6417),range(17594,17603),TICKERS)}
TABLES = ("SUBMISSION","REGISTRANT","FUND_REPORTED_INFO","MONTHLY_TOTAL_RETURN")
FIRST = "2019q4"
LAST = "2026q3"


def get(url, limit, byte_range=None):
    headers = {"User-Agent":AGENT,"Accept-Encoding":"identity"}
    if byte_range is not None:
        headers["Range"]=f"bytes={byte_range[0]}-{byte_range[1]}"
    for attempt in range(3):
        time.sleep(.20)
        try:
            with urlopen(Request(url,headers=headers),timeout=25) as response:
                if byte_range is not None and response.status!=206:
                    raise ValueError("Server does not support partial retrieval of this public ZIP")
                data=response.read(limit+1)
                if len(data)>limit:
                    raise ValueError("SEC response exceeds bounded download size")
                return data,dict(response.headers.items()),response.headers.get("Content-Range")
        except (OSError,HTTPError,URLError) as exc:
            if isinstance(exc,HTTPError) and exc.code not in (429,500,502,503,504):
                raise
            if attempt==2:
                raise
            retry=(getattr(exc,"headers",{}) or {}).get("Retry-After","")
            if retry and not retry.isdigit():
                raise
            if retry and int(retry)>120:
                raise
            time.sleep(max(2**attempt,int(retry or 0)))


class Catalog(HTMLParser):
    def __init__(self):
        super().__init__()
        self.urls={}
    def handle_starttag(self,tag,attrs):
        if tag!="a":
            return
        href=dict(attrs).get("href","")
        url=urljoin(SITE,href)
        m=re.search(r"/(20\d{2}q[1-4])_nport\.zip$",url,re.I)
        if m and urlsplit(url).netloc=="www.sec.gov":
            self.urls[m[1].lower()]=url


class RemoteZip(io.RawIOBase):
    """Bounded seekable read-only window on an official quarterly archive."""
    def __init__(self,url):
        self.url=url
        self.offset=0
        self.bytes_read=0
        self.cache_start=0
        self.cache=b""
        _,_,content=get(url,1,(0,0))
        match=re.fullmatch(r"bytes 0-0/(\d+)",content or "")
        if not match:
            raise ValueError("Unexpected SEC range-size response")
        self.size=int(match[1])
    def seekable(self):
        return True
    def tell(self):
        return self.offset
    def seek(self,offset,whence=0):
        new=(0,self.offset,self.size)[whence]+offset
        if new<0:
            raise OSError("Invalid negative seek")
        self.offset=new
        return new
    def read(self,size=-1):
        size=min(self.size-self.offset,size if size>=0 else self.size)
        if size<=0:
            return b""
        if not (self.cache_start<=self.offset and self.offset+size<=self.cache_start+len(self.cache)):
            end=min(self.size,self.offset+max(32768,size))-1
            if end-self.offset+1>20_000_000 or self.bytes_read>80_000_000:
                raise ValueError("Unexpected SEC member size")
            self.cache,_,content=get(self.url,end-self.offset+1,(self.offset,end))
            if content!=f"bytes {self.offset}-{end}/{self.size}" or len(self.cache)!=end-self.offset+1:
                raise ValueError("SEC returned an inconsistent byte window")
            self.bytes_read+=len(self.cache)
            self.cache_start=self.offset
        start=self.offset-self.cache_start
        self.offset+=size
        return self.cache[start:start+size]


def iso(value):
    for fmt in ("%Y-%m-%d","%d-%b-%Y","%d-%b-%y","%d-%B-%Y"):
        try:
            return datetime.strptime(value,fmt).date()
        except ValueError:
            continue
    raise ValueError("Unknown filing date format: "+value)


def nav_rows(tables):
    def rows(name):
        return csv.DictReader(io.StringIO(tables[name].decode("utf-8-sig")),delimiter="\t")
    owners={r["ACCESSION_NUMBER"]:int(r["CIK"]) for r in rows("REGISTRANT")
            if r.get("CIK","").strip() and int(r["CIK"]) in {1064641,884394}}
    filings={r["ACCESSION_NUMBER"]:r for r in rows("SUBMISSION") if r["ACCESSION_NUMBER"] in owners
             and r["SUB_TYPE"] in {"NPORT-P","NPORT-P/A"}}
    funds={}
    for r in rows("FUND_REPORTED_INFO"):
        a=r["ACCESSION_NUMBER"]
        if a not in filings:
            continue
        if owners[a]==884394:
            funds[a]=("SPY",None)
        elif r["SERIES_ID"] in SERIES:
            funds[a]=SERIES[r["SERIES_ID"]]
    found=[]
    for r in rows("MONTHLY_TOTAL_RETURN"):
        a=r["ACCESSION_NUMBER"]
        if a not in funds:
            continue
        ticker,cl=funds[a]
        if cl and r["CLASS_ID"] and r["CLASS_ID"]!=cl:
            raise ValueError(f"Class/series identity mismatch at {a}")
        filed=iso(filings[a]["FILING_DATE"])
        end=iso(filings[a]["REPORT_DATE"])
        if end>filed:
            raise ValueError("Report date after filing date")
        for k in (1,2,3):
            period=end.year*12+end.month-1 + k-3
            year,month=divmod(period,12)
            factor=Decimal(r["MONTHLY_TOTAL_RETURN"+str(k)])/100
            if not factor.is_finite() or factor<=-1:
                raise ValueError("Invalid reported total return")
            found.append(dict(month=year*100+month+1,ticker=ticker,total_return=str(factor),
                              available_date=filed.isoformat(),accession=a,
                              source=f"https://www.sec.gov/Archives/edgar/data/{owners[a]}/{a.replace('-','')}/primary_doc.xml",
                              report_date=end.isoformat(),filing_type=filings[a]["SUB_TYPE"],class_id=r["CLASS_ID"]))
    return found


def write(path, rows):
    with path.open("w",encoding="utf-8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def acquire(out,first=FIRST,last=LAST):
    out.mkdir(parents=True,exist_ok=True)
    source,_headers,_=get(SITE,1_500_000)
    catalog=Catalog()
    catalog.feed(source.decode("utf-8"))
    periods=[f"{y}q{q}" for y in range(2019,2027) for q in (1,2,3,4) if first<=f"{y}q{q}"<=last]
    if not periods or any(p not in catalog.urls for p in periods):
        raise ValueError(f"Incomplete SEC catalog for {periods}")
    evidence=[]
    all_rows=[]
    for period in periods:
        url=catalog.urls[period]
        sidecar=out/(period+".json.gz")
        if sidecar.exists():
            item=json.loads(gzip.decompress(sidecar.read_bytes()))
            if item["url"]!=url or item["period"]!=period:
                raise ValueError("Existing vintage archive is from another series")
        else:
            handle=RemoteZip(url)
            tables={}
            with ZipFile(handle) as z:
                for key in TABLES:
                    candidates=[name for name in z.namelist() if Path(name).name.upper() in {key+".TSV",key+".TXT"}]
                    if len(candidates)!=1:
                        raise ValueError(f"Unexpected {key} membership: {z.namelist()[:12]}")
                    tables[key]=z.read(candidates[0])
            item=dict(period=period,url=url,archive_bytes=handle.size,received_bytes=handle.bytes_read,
                      download_utc=datetime.now(timezone.utc).isoformat(),
                      members_sha256={k:hashlib.sha256(v).hexdigest() for k,v in tables.items()},rows=nav_rows(tables))
            temporary=sidecar.with_suffix(".tmp")
            temporary.write_bytes(gzip.compress(json.dumps(item,sort_keys=True).encode(),mtime=0))
            temporary.replace(sidecar)
        evidence.append({k:v for k,v in item.items() if k!="rows"})
        all_rows.extend(item["rows"])
        print(period,len(item["rows"]),"monthly return disclosures",flush=True)
    latest={}
    for r in sorted(all_rows,key=lambda x:(x["available_date"],x["accession"])):
        key=r["ticker"],r["month"]
        if key not in latest:
            latest[key]=r
    if not latest or {r["ticker"] for r in latest.values()}!=set(TICKERS)|{"SPY"}:
        raise ValueError("All ten predeclared funds required")
    write(out/"etf_monthly.csv",sorted(latest.values(),key=lambda r:(r["month"],r["ticker"])))
    write(out/"etf_vintages.csv",sorted(all_rows,key=lambda r:(r["month"],r["ticker"],r["available_date"],r["accession"])))
    manifest=dict(catalog_url=SITE,dates="Filing date indicates public dissemination. Rules compare filed dates with decision cutoffs.",
                  vintages=evidence,calendar="Report quarter MON1–MON3 chronological, all percentages divided by 100.",
                  duplicate_disclosures=len(all_rows)-len(latest),earliest=min(r["month"] for r in all_rows),
                  latest=max(r["month"] for r in all_rows),distinct_rows=len(latest))
    (out/"etf_provenance.json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print(f"{len(latest)} first-publication monthly return rows for {len(TICKERS)+1} funds",flush=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--first",default=FIRST)
    p.add_argument("--last",default=LAST)
    a=p.parse_args()
    acquire(a.out,a.first,a.last)
