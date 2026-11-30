"""Daily read-only, versioned Bitstamp spot reference for the fixed seven-day study."""
import argparse
import csv
from datetime import datetime, timezone
from decimal import Decimal
import gzip
import hashlib
import io
import json
from pathlib import Path
import re
from tempfile import TemporaryDirectory
from urllib.error import HTTPError
from urllib.request import Request, urlopen

REPO = "ff137/bitstamp-btcusd-minute-data"
UPDATE = "data/updates/btcusd_bitstamp_1min_latest.csv"
LICENSE_BLOB = "63499919d91fe2782df28294e0473993b171c077"
UTC = timezone.utc
START = int(datetime(2026,11,30,0,15,tzinfo=UTC).timestamp())
END = START + 7*86400
CATCHUP_END = int(datetime(2026,12,9,tzinfo=UTC).timestamp())
TAIL_SIZE = 2*1024*1024
FULL_CAP = 72*1024*1024
HEADER = ["timestamp","open","high","low","close","volume"]


def utc(seconds):
    return datetime.fromtimestamp(seconds,UTC).isoformat()


def get(url,limit,range_header=None):
    headers={"User-Agent":"spot-reference-research/1.0","Accept-Encoding":"identity"}
    if range_header:
        headers["Range"]=range_header
    with urlopen(Request(url,headers=headers),timeout=30) as response:
        body=response.read(limit+1)
        if len(body)>limit:
            raise ValueError("Source response exceeds its byte ceiling")
        return body, response.status, response.headers.get("Content-Range","")


def git_blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def get_update(source):
    """Some GitHub CDN routes explicitly decline suffix ranges; use the same pinned file."""
    try:
        return get(source,FULL_CAP,"bytes=-"+str(TAIL_SIZE)),None
    except HTTPError as err:
        if err.code not in {416,501}:
            raise
        reason=err.code
        err.close()
    return get(source,FULL_CAP),reason


def verify_header(source):
    request=Request(source,headers={"User-Agent":"spot-reference-research/1.0","Range":"bytes=0-255","Accept-Encoding":"identity"})
    with urlopen(request,timeout=30) as res:
        if res.status==206 and not (res.headers.get("Content-Range") or "").startswith("bytes 0-"):
            raise ValueError("Source did not return the start of the file")
        data=res.read(256)
    header,sep,_=data.decode("utf-8-sig").partition("\n")
    if not sep or [x.strip().lower() for x in header.split(",")]!=HEADER:
        raise ValueError("Unexpected update-file column order")


def decode_window(body,status,content_range):
    """Validate a suffix response before discarding the potentially partial first line."""
    if status==200:
        csv_text=body.decode("utf-8-sig")
        header,sep,lines=csv_text.partition("\n")
        if not sep or [h.strip().lower() for h in header.split(",")]!=HEADER:
            raise ValueError("Unexpected full CSV schema")
        return lines,len(body),False
    match=re.fullmatch(r"bytes (\d+)-(\d+)/(\d+)",content_range)
    if status!=206 or not match:
        raise ValueError("Invalid partial response")
    offset,last,size=map(int,match.groups())
    if offset>last or last+1!=size or len(body)!=last-offset+1 or len(body)>TAIL_SIZE:
        raise ValueError("The received bytes do not match the requested source suffix")
    if offset==0:
        return decode_window(body,200,"")
    first=body.find(b"\n")
    if first<0:
        raise ValueError("Suffix contains no whole rows")
    return body[first+1:].decode("utf-8"),size,True


def parse(lines,as_of,suffix):
    records={}
    earliest=latest=None
    observation_end=min(END,as_of//60*60)
    for row in csv.reader(io.StringIO(lines)):
        if len(row)!=6:
            raise ValueError("Unexpected minute row")
        ts=int(row[0])
        if ts%60 or (latest is not None and ts<=latest):
            raise ValueError(f"Non-increasing or off-minute source timestamp {ts}")
        latest=ts
        if earliest is None:
            earliest=ts
        if START<=ts<observation_end:
            o,h,l,c,v=(Decimal(x) for x in row[1:])
            if not all(x.is_finite() for x in (o,h,l,c,v)) or not 0<l<=min(o,c)<=max(o,c)<=h or v<0:
                raise ValueError(f"Invalid source candle at {ts}")
            records[ts]=(o,h,l,c,v)
    if latest is None or (suffix and earliest>START):
        raise ValueError("Source window is empty or suffix no longer covers the campaign")
    return records,latest


def hour_rows(records,as_of):
    rows=[]
    for hour in range(START//3600*3600,END,3600):
        first,last=max(START,hour),min(END,hour+3600)
        expected=(last-first)//60
        elapsed=max(0,min(last,as_of//60*60)-first)//60
        seen=[records[t] for t in range(first,last,60) if t in records]
        traded=[row for row in seen if row[4]>0]
        if not elapsed:
            state="pending"
        elif not seen:
            state="awaiting_source"
        elif len(seen)<elapsed:
            state="incomplete_source"
        elif elapsed<expected:
            state="in_progress"
        else:
            state="complete"
        rows.append(dict(hour_start_utc=utc(hour),segment_start_utc=utc(first),segment_end_utc=utc(last),
                         target_minutes=expected,elapsed_minutes=elapsed,published_minutes=len(seen),
                         missing_elapsed_minutes=elapsed-len(seen),positive_volume_minutes=len(traded),
                         zero_volume_minutes=len(seen)-len(traded),status=state,
                         first_traded_open=traded[0][0] if traded else None,
                         traded_high=max((r[1] for r in traded),default=None),
                         traded_low=min((r[2] for r in traded),default=None),
                         last_traded_close=traded[-1][3] if traded else None,
                         observed_volume_btc=sum((r[4] for r in traded),Decimal(0)) if seen else None))
    return rows


def csv_bytes(header,rows):
    out=io.StringIO(newline="")
    writer=csv.writer(out,lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def capture(out,revision=None):
    began=datetime.now(UTC)
    if not START<=began.timestamp()<CATCHUP_END:
        print("Outside the fixed 2026 capture and catch-up window. No data requested.")
        return
    if revision is None:
        ref,_,_=get(f"https://api.github.com/repos/{REPO}/git/ref/heads/main",256*1024)
        obj=json.loads(ref)["object"]
        if obj["type"]!="commit":
            raise ValueError("Source branch did not resolve to a commit")
        revision=obj["sha"]
    if not re.fullmatch(r"[a-f0-9]{40}",revision):
        raise ValueError("Use a full source commit SHA")
    root=f"https://raw.githubusercontent.com/{REPO}/{revision}"
    terms,_,_=get(root+"/DATA_LICENSE",65536)
    if git_blob(terms)!=LICENSE_BLOB:
        raise ValueError("Source license changed; review before redistributing observations")
    source=root+"/"+UPDATE
    (body,status,content_range),fallback_status=get_update(source)
    lines,size,suffix=decode_window(body,status,content_range)
    if suffix:
        verify_header(source)
    completed=datetime.now(UTC)
    as_of=int(completed.timestamp())
    records,latest=parse(lines,as_of,suffix)
    rows=hour_rows(records,as_of)
    data=csv_bytes(HEADER,((t,*record) for t,record in sorted(records.items())))
    hourly=csv_bytes(rows[0].keys(),(r.values() for r in rows))
    meta=dict(source=source,revision=revision,request_start_utc=began.isoformat(),received_utc=completed.isoformat(),
              anchor_utc=utc(START),end_exclusive_utc=utc(END),response_status=status,
              range_fallback_http_status=fallback_status,
              content_range=content_range,source_file_bytes=size,transferred_csv_bytes=len(body),
              transfer_sha256=hashlib.sha256(body).hexdigest(),minute_csv_sha256=hashlib.sha256(data).hexdigest(),
              hourly_csv_sha256=hashlib.sha256(hourly).hexdigest(),latest_archive_minute_end_utc=utc(latest+60),
              source_end_to_receipt_seconds=as_of-latest-60,observed_minutes=len(records),
              positive_volume_minutes=sum(r[4]>0 for r in records.values()),
              complete_standard_utc_hours=sum(r["target_minutes"]==60 and r["status"]=="complete" for r in rows),
              license_url=root+"/DATA_LICENSE",license_git_blob=LICENSE_BLOB)
    out.mkdir(parents=True,exist_ok=True)
    des=out/(completed.strftime("%Y%m%dT%H%M%S%fZ")+"-"+revision[:12])
    with TemporaryDirectory(dir=out) as tmp:
        stage=Path(tmp)/"recording"
        stage.mkdir()
        (stage/"minutes.csv.gz").write_bytes(gzip.compress(data,mtime=0))
        (stage/"hourly.csv").write_bytes(hourly)
        (stage/"provenance.json").write_text(json.dumps(meta,indent=2)+"\n",encoding="utf-8")
        (stage/"DATA_LICENSE.md").write_bytes(terms)
        (stage/"ATTRIBUTION.md").write_text(
            "Bitstamp BTC/USD minute data, github.com/ff137/bitstamp-btcusd-minute-data. "
            "Only the API-collected daily updates are used. Filtered to the study window and "
            "aggregated to UTC hour segments using positive-volume minutes. "
            "Data and adaptations here are CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). "
            "The source and full revision are in provenance.json. No affiliation or endorsement.\n",encoding="utf-8")
        stage.rename(des)
    print(json.dumps(meta,sort_keys=True))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out",type=Path,default=Path("exports/spot-forward"))
    cli.add_argument("--revision",help="Exact source SHA, default resolves current upstream main once")
    args=cli.parse_args()
    capture(args.out,args.revision)
