"""Deterministic, chronological two-leg execution model. No network code."""
from decimal import Decimal as D, ROUND_CEILING, ROUND_HALF_EVEN
from itertools import product
from urllib.parse import urlsplit
from feeds import number, stamp

CENT = D(".01")
VENUES = ("PM","K")
CASES = {"overtime","cancellation","postponement","suspension","forfeit","void","tie"}
MAX_AGE = 3000

def match(a,b,reviews,now):
    if a["venue"]!="PM" or b["venue"]!="K" or a["yes"]==a["no"] or {a["yes"],a["no"]}!={b["yes"],b["no"]}:
        return "team mismatch", None
    if a["start"]!=b["start"] or now>=a["start"]:
        return "time mismatch or started", None
    terms = " ".join(str(x).lower() for m in (a,b) for x in m["terms"] if x)
    if "fair price" in terms or "fair market price" in terms:
        return "independent fair-price settlement", None
    templates={urlsplit(str(m["terms"][-1])).path.lower().rstrip("/") for m in (a,b) if m["terms"]}
    if templates & {"/files/product-terms/aec.pdf","/contract_terms/basketballgamewin.pdf"}:
        return "reviewed product permits discretionary settlement", None
    if not all(all(m["terms"]) for m in (a,b)):
        return "missing settlement terms", None
    candidates = [r for r in reviews if r.get("markets")==[a["market"],b["market"]]
                  and r.get("hashes")==[a["rule_hash"],b["rule_hash"]]
                  and r.get("reviewed_ms",now+1)<=now<r.get("expires_ms",0)]
    if len(candidates)!=1:
        return "missing unique point-in-time rule review", None
    r = candidates[0]
    if not r.get("evidence") or set(r.get("abnormal",{}))!=CASES:
        return "incomplete settlement evidence", None
    # Each listed vector is a jointly possible payout to a PM YES and a K YES.
    # Reviewers must enumerate ALL possibilities for each exceptional case.
    outcomes = {}
    for case, vectors in r["abnormal"].items():
        if not vectors:
            return "missing scenario payout", None
        for n,v in enumerate(vectors):
            if len(v)!=2 or any(not 0<=number(p)<=1 for p in v):
                return "invalid payout range", None
            outcomes[f"{case}_{n}"] = list(map(number,v))
    return "reviewed",outcomes

def sweep(book,qty,limit=D(1)):
    remain, cost, fills = D(qty), D(0), []
    for p,q in book:
        p,q = number(p),number(q)
        if p>limit or not remain:
            break
        taken = min(q,remain)
        fills.append((p,taken))
        cost += p*taken
        remain -= taken
    return D(qty)-remain,cost,fills

def fee(venue,fills,rate,stress):
    total = D(0)
    for p,q in fills:
        raw = rate*stress*q*p*(1-p)
        if venue=="PM":
            total += raw.quantize(CENT,rounding=ROUND_HALF_EVEN)
        else:
            total += (q*p+raw).quantize(D(".0001"),rounding=ROUND_CEILING)-q*p
    return total

def fresh(book,now):
    if not book or not book["valid"] or not 0<=now-book["received"]<=MAX_AGE:
        return False
    if "orderbook_fp" in book.get("raw",{}) and not book.get("exchange"):
        return False
    return not book.get("exchange") or -1000<=now-stamp(book["exchange"])<=MAX_AGE

class Paper:
    def __init__(self,capital="100",latency=500,stress="1",max_qty=10,depth_factor="1",drop_leg="none"):
        self.capital,self.latency,self.stress,self.max_qty = number(capital),int(latency),number(stress),int(max_qty)
        if self.capital<=0 or self.latency<0 or self.stress<=0 or not 1<=self.max_qty<=1000:
            raise ValueError("invalid scenario")
        self.cash = [self.capital/2,self.capital/2]
        self.depth_factor=number(depth_factor)
        self.drop_leg=drop_leg
        if not 0<=self.depth_factor<=1 or drop_leg not in {"none","PM","K","both"}:
            raise ValueError("invalid arrival stress")
        self.episodes, self.pending, self.used, self.positions = {},{},set(),{}
        self.signals,self.executions = [],[]
        self.realized=self.peak=self.drawdown=self.failure_loss=D(0)
        self.equity_peak=self.capital
        self.marked_drawdown=D(0)
        self.latest={}
        self.peak_locked=D(0)
        self.peak_open_cost=D(0)

    def quotes(self,ms,books,sides,payoffs):
        asks = [b[s] for b,s in zip(books,sides)]
        if any(not book for book in asks):
            return
        top_sum = sum(number(book[0][0]) for book in asks)
        if top_sum>=1:
            return
        rates = [number(m["rate"]) if m["rate"] is not None else None for m in ms]
        known = None not in rates
        best = None
        executable_qty = 0
        for qty in range(1,self.max_qty+1):
            walks = [sweep(book,qty) for book in asks]
            if any(n!=qty for n,_,_ in walks):
                break
            costs = [w[1] for w in walks]
            fees = [fee(v,w[2],r,self.stress) for v,w,r in zip(VENUES,walks,rates)] if known else None
            total = sum(costs)
            if fees and any(c+f>cash for c,f,cash in zip(costs,fees,self.cash)):
                break
            gross = qty-total
            payout = {"team_a":D(qty),"team_b":D(qty)}
            if payoffs:
                for case, vector in payoffs.items():
                    payout[case]=qty*sum(p if s=="yes" else 1-p for p,s in zip(vector,sides))
            else:
                payout["unverified_lower_bound"]=D(0)
            net = min(payout.values())-total-sum(fees) if known else None
            offer = dict(qty=qty,cost=total,fees=sum(fees) if known else None,slippage=total-qty*top_sum,
                         gross=gross,normal_net=gross-sum(fees) if known else None,net=net,
                         roi=net/(total+sum(fees)) if known else None,payout=payout,
                         limits=[w[2][-1][0] for w in walks],rates=rates,top_sum=top_sum)
            if known and any(self.reserve(offer,i)>self.cash[i] for i in range(2)):
                break
            if net is not None and net>0 and payoffs:
                executable_qty=qty
            # Select the quantity with the largest worst-case dollar gain.
            if best is None or (net is not None and net>best["net"]):
                best=offer
        result=best or dict(qty=0,top_sum=top_sum,net=None)
        result["available_qty"]=min(sum(number(q) for _,q in book) for book in asks)
        result["executable_qty"]=executable_qty
        return result

    def observe(self,ms,books,now,reviews):
        a,b=ms
        game=(a["event"],b["event"])
        pair=(a["market"],b["market"])
        reason,scenarios = match(a,b,reviews,now)
        if game in self.pending and self.pending[game]["pair"]==pair:
            self.fill(game,books,now)
        for pm_side in ("yes","no"):
            k_side="no" if a[pm_side]==b["yes"] else "yes"
            sides=(pm_side,k_side)
            key=pair+sides
            offer=None
            sampled=all(book and 0<=now-book["received"]<=MAX_AGE for book in books)
            trusted=all(fresh(book,now) for book in books)
            if sampled and now<min(m["start"] for m in ms):
                offer=self.quotes(ms,books,sides,scenarios)
            if not offer:
                self.episodes.pop(key,None)
                continue
            eligible = trusted and reason=="reviewed" and offer["net"] is not None and offer["net"]>0
            if not eligible:
                offer["executable_qty"]=0
            detail=reason if trusted else reason+"; stale or invalid book"
            previous=self.episodes.get(key)
            if previous is None or now-previous["last_ms"]>MAX_AGE or previous["eligible"]!=eligible or previous["reason"]!=detail:
                entry=dict(pm=pair[0],kalshi=pair[1],pm_side=pm_side,k_side=k_side,first_ms=now,
                           last_ms=now,eligible=eligible,reason=detail,**offer)
                self.episodes[key]=entry
                self.signals.append(entry)
            else:
                previous["last_ms"]=now
            if eligible and game not in self.used:
                self.used.add(game)
                self.pending[game]=dict(pair=pair,sides=sides,decision=now,due=now+self.latency,
                    deadline=min(now+self.latency+MAX_AGE,a["start"]),legs=[None,None],**offer)
                # Reserve the limit cost plus conservative per-leg fee before other games.
                reserve=[self.reserve(offer, i) for i in range(2)]
                if any(r>cash for r,cash in zip(reserve,self.cash)):
                    del self.pending[game]
                    self.used.remove(game)
                    continue
                self.pending[game]["reserve"]=reserve
                self.cash=[c-r for c,r in zip(self.cash,reserve)]

    def reserve(self,offer,i):
        # Conservative upper bound allowing many small fills and half-cent rounding.
        q=offer["qty"]
        return q*offer["limits"][i]+q*offer["rates"][i]*self.stress/2+D(".01")*q

    def fill(self,game,books,now):
        p=self.pending[game]
        for i,book in enumerate(books):
            if p["legs"][i] is not None or not book:
                continue
            if p["decision"]>=book["sent"] or not p["due"]<=book["sent"]<=book["received"]<p["deadline"]:
                continue
            if not fresh(book,now) or (book.get("exchange") and stamp(book["exchange"])<p["due"]):
                p["legs"][i]=(D(0),D(0),D(0),book["received"])
                continue
            depth=book[p["sides"][i]]
            if self.drop_leg in {VENUES[i],"both"}:
                depth=[]
            elif self.depth_factor!=1:
                depth=[(px,number(size)*self.depth_factor) for px,size in depth]
            n,cost,fills=sweep(depth,p["qty"],p["limits"][i])
            p["legs"][i]=(n,cost,fee(VENUES[i],fills,p["rates"][i],self.stress),book["received"])
        if None not in p["legs"] or now>=p["deadline"]:
            self.finish(game,now)

    def expire(self,now):
        for game,p in list(self.pending.items()):
            if now>=p["deadline"]:
                self.finish(game,now)

    def mark(self,now,updated):
        """Conservative liquidation value of recorded fills at available bid depth."""
        self.latest.update(updated)
        self.peak_locked=max(self.peak_locked,self.capital+self.realized-sum(self.cash))
        spent=sum(sum(row[k] for k in ("pm_cost","k_cost","pm_fee","k_fee")) for row in self.positions.values())
        spent+=sum(leg[1]+leg[2] for order in self.pending.values() for leg in order["legs"] if leg)
        self.peak_open_cost=max(self.peak_open_cost,spent)
        value=sum(self.cash)
        def proceeds(venue,market,side,qty,rate):
            book=self.latest.get((venue,market))
            if not qty or not fresh(book,now):
                return D(0)
            opposite="no" if side=="yes" else "yes"
            filled,opposite_cost,walk=sweep(book[opposite],qty)
            sell_fee=fee(venue,[(1-p,q) for p,q in walk],rate,self.stress)
            return max(D(0),filled-opposite_cost-sell_fee)
        for p in self.pending.values():
            value+=sum(p["reserve"])
            for i,leg in enumerate(p["legs"]):
                if leg:
                    value+=proceeds(VENUES[i],p["pair"][i],p["sides"][i],leg[0],p["rates"][i])-leg[1]-leg[2]
        for pair,r in self.positions.items():
            for i,prefix in enumerate(("pm","k")):
                value+=proceeds(VENUES[i],pair[i],r[prefix+"_side"],r[prefix+"_qty"],r[prefix+"_rate"])
        self.equity_peak=max(self.equity_peak,value)
        self.marked_drawdown=max(self.marked_drawdown,self.equity_peak-value)

    def finish(self,game,now):
        p=self.pending.pop(game)
        legs=[l or (D(0),D(0),D(0),None) for l in p["legs"]]
        spent=[l[1]+l[2] for l in legs]
        self.cash=[c+r-s for c,r,s in zip(self.cash,p["reserve"],spent)]
        n1,n2=legs[0][0],legs[1][0]
        status="full" if n1==n2==p["qty"] else "failed" if n1+n2==0 else "partial"
        row=dict(pm=p["pair"][0],kalshi=p["pair"][1],decision_ms=p["decision"],observed_ms=now,
                 pm_side=p["sides"][0],k_side=p["sides"][1],requested=p["qty"],pm_qty=n1,k_qty=n2,
                 pm_cost=legs[0][1],k_cost=legs[1][1],pm_fee=legs[0][2],k_fee=legs[1][2],
                 pm_fill_ms=legs[0][3],k_fill_ms=legs[1][3],unhedged=abs(n1-n2),status=status,
                 pm_rate=p["rates"][0],k_rate=p["rates"][1],
                 settled_ms=None,holding_ms=None,pnl=None)
        self.executions.append(row)
        if n1+n2:
            self.positions[p["pair"]]=row

    def settle(self,pair,yes_payouts,now):
        row=self.positions.get(pair)
        if row is None or now<row["observed_ms"]:
            return
        if any(not 0<=number(p)<=1 for p in yes_payouts):
            raise ValueError("invalid final payout")
        proceeds=[number(p) if row[s]=="yes" else 1-number(p) for p,s in zip(yes_payouts,("pm_side","k_side"))]
        gains=[proceeds[0]*row["pm_qty"],proceeds[1]*row["k_qty"]]
        self.cash=[c+g for c,g in zip(self.cash,gains)]
        pnl=sum(gains)-sum(row[k] for k in ("pm_cost","k_cost","pm_fee","k_fee"))
        filled_times=[row[p+"_fill_ms"] for p in ("pm","k") if row[p+"_qty"]>0]
        row.update(settled_ms=now,holding_ms=now-min(filled_times),pnl=pnl)
        self.realized+=pnl
        self.peak=max(self.realized,self.peak)
        self.drawdown=max(self.drawdown,self.peak-self.realized)
        if row["status"]!="full":
            self.failure_loss+=max(D(0),-pnl)
        del self.positions[pair]
        self.mark(now,{})

    def metrics(self):
        full=sum(r["status"]=="full" for r in self.executions)
        settled=[r for r in self.executions if r["pnl"] is not None]
        margins=[r["roi"] for r in self.signals if r["eligible"]]
        return dict(capital=self.capital,latency_ms=self.latency,fee_multiplier=self.stress,depth_factor=self.depth_factor,drop_leg=self.drop_leg,
            detected=len(self.signals),executable=sum(r["eligible"] for r in self.signals),
            attempts=len(self.executions),pending=len(self.pending),full=full,
            success_rate=D(full)/len(self.executions) if self.executions else None,
            settled=len(settled),open_positions=len(self.positions),locked=self.capital+self.realized-sum(self.cash),
            realized_pnl=self.realized,return_on_capital=self.realized/self.capital,
            max_realized_drawdown=self.drawdown,max_marked_drawdown=self.marked_drawdown,failure_losses=self.failure_loss,
            peak_locked=self.peak_locked,peak_utilization=self.peak_locked/self.capital,peak_open_cost=self.peak_open_cost,
            incomplete_rate=D(len(self.executions)-full)/len(self.executions) if self.executions else None,
            average_duration_ms=sum(r["last_ms"]-r["first_ms"] for r in self.signals)/len(self.signals) if self.signals else None,
            average_margin=sum(margins)/len(margins) if margins else None)
