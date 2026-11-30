import unittest
from datetime import date
from decimal import Decimal as D

import issuer_nav as model
import etf_study as study


class NavReconstructionTests(unittest.TestCase):
    def test_issuer_dates_and_nominal_split_basis(self):
        self.assertEqual(model.day("45565"), date(2024,9,30))
        self.assertEqual(model.day("05-Dec-2025"), model.SPLIT_DAY)
        anchor, before, split = date(2024,9,30), date(2025,12,4), model.SPLIT_DAY
        raw = {anchor:D("96.42"),before:D("90"),split:D("45")}
        self.assertEqual(model.normalize_nav(raw,"XLB"),raw)
        adjusted = {anchor:D("48.21"),before:D("45"),split:D("45")}
        self.assertEqual(model.normalize_nav(adjusted,"XLB"),raw)
        with self.assertRaisesRegex(ValueError,"per-share check"):
            model.normalize_nav({**raw,anchor:D("42")},"XLB")

    def test_cross_month_paydate_claim_is_uninvested_until_payment(self):
        jan = study.serial(202001)
        d0, ex, pay, end = date(2020,1,31), date(2020,2,28), date(2020,3,2), date(2020,3,31)
        nav = {t: {d0:D(100),ex:D(80),pay:D(40),end:D(80)} for t in study.SYMBOLS}
        events = {t:{} for t in study.SYMBOLS}
        events["XLF"][ex] = (pay,D(20),"cash")
        sessions = {jan:[d0],jan+1:[ex],jan+2:[pay,end]}
        months = {(i,t):study.Return(0.,end) for i in sessions for t in study.SYMBOLS}
        actual = model.delayed_reinvestment(nav,events,months,sessions)
        self.assertEqual(actual[jan+1,"XLF"].value,0)
        self.assertAlmostEqual(actual[jan+2,"XLF"].value,.2)
        self.assertEqual(actual[jan+2,"XLE"].value,0.)

    def test_whole_share_dividend_claim_unavailable_for_rebalance(self):
        jan = study.serial(202001)
        d0, ex, pay, end = date(2020,1,31),date(2020,2,28),date(2020,3,2),date(2020,3,31)
        nav = {t:{d0:D(100),ex:D(80),pay:D(100),end:D(100)} for t in study.SYMBOLS}
        nav["XLE"][ex] = D(100)
        ev = {t:{} for t in study.SYMBOLS}
        ev["XLF"][ex] = (pay,D(20),"cash")
        sessions = {jan:[d0],jan+1:[ex],jan+2:[pay,end]}
        signals = {jan+1:{"rotation":(("XLF",),"ranked")},jan+2:{"rotation":(("XLE",),"ranked")}}
        rows = model.integer_path(nav,ev,{jan+1:0.,jan+2:0.},sessions,[jan+1,jan+2],"rotation",signals,0,100)
        self.assertEqual([r[1] for r in rows],[1.,1.])
        self.assertAlmostEqual(rows[1][2],.8)
        self.assertAlmostEqual(rows[1][4],.8)

    def test_split_doubles_units_without_creating_return(self):
        i=study.serial(202512)
        d0, ds = date(2025,11,28),model.SPLIT_DAY
        nav={t:{d0:D(100),ds:D(50)} for t in study.SYMBOLS}
        ev={t:{} for t in study.SYMBOLS}
        rows=model.integer_path(nav,ev,{i:0},{i-1:[d0],i:[ds]},[i],"rotation",
                                {i:{"rotation":(("XLB",),"ranked")}},0,200)
        self.assertEqual(rows[0][1],1.)

    def test_in_kind_is_priced_in_dollars_on_payable_sale(self):
        i=study.serial(201609)
        d0, ex, paid = date(2016,8,31),model.SPIN_DAY,date(2016,9,22)
        nav={t:{d0:D(100),ex:D(95),paid:D(95)} for t in study.SYMBOLS}
        nav["XLRE"]={ex:D(30),paid:D(32)}
        ev={t:{} for t in study.SYMBOLS}
        ev["XLF"][ex]=(paid,model.XLRE_ENTITLEMENT,"in_kind")
        rows=model.integer_path(nav,ev,{i:0},{i-1:[d0],i:[ex,paid]},[i],"rotation",
                                {i:{"rotation":(("XLF",),"ranked")}},0,100)
        self.assertAlmostEqual(rows[0][1],float((95+32*model.XLRE_ENTITLEMENT)/100))

    def test_equity_only_path_refuses_missing_signal(self):
        with self.assertRaisesRegex(ValueError,"targets"):
            model.equity_only({}, 202601, 202610)


if __name__ == "__main__":
    unittest.main()
