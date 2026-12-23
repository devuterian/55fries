#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import secrets
from datetime import datetime, timedelta, timezone
from pathlib import Path

if __package__:
    from . import seller_privacy
else:
    import seller_privacy
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "data" / "catalog" / "products.json"
KST = timezone(timedelta(hours=9))

ALIASES = {
    "Osmo Action 4": ("osmoaction4", "오즈모액션4"),
    "Osmo Action 5 Pro": ("osmoaction5pro", "오즈모액션5프로"),
    "Osmo Action 6": ("osmoaction6", "오즈모액션6"),
    "Osmo Pocket 3": ("osmopocket3", "오즈모포켓3"),
    "Osmo Pocket 4": ("osmopocket4", "오즈모포켓4"),
    "Osmo Pocket 4P": ("osmopocket4p", "오즈모포켓4p"),
    "Galaxy Z Flip7": ("galaxyzflip7", "갤럭시z플립7", "갤럭시플립7", "zflip7"),
    "Galaxy Z Fold6": ("galaxyzfold6", "갤럭시z폴드6", "갤럭시폴드6", "zfold6"),
    "Galaxy Z Fold7": ("galaxyzfold7", "갤럭시z폴드7", "갤럭시폴드7", "zfold7"),
    "iPhone 15 Pro": ("iphone15pro", "아이폰15프로"),
    "iPhone 16": ("iphone16", "아이폰16"),
    "iPhone 16 Plus": ("iphone16plus", "아이폰16플러스"),
    "iPhone 16 Pro": ("iphone16pro", "아이폰16프로"),
    "iPhone 17": ("iphone17", "아이폰17"),
    "iPhone 17 Plus": ("iphone17plus", "아이폰17플러스"),
    "iPhone 17 Pro": ("iphone17pro", "아이폰17프로"),
    "iPhone Air": ("iphoneair", "아이폰에어", "아이폰17에어", "iphone17air"),
    "Sony FX3": ("sonyfx3", "소니fx3", "fx3"),
    "Sony a6400": ("sonya6400", "소니a6400", "a6400"),
    "Sony a6700": ("sonya6700", "소니a6700", "a6700"),
    "Sony a7 III": ("sonya7iii", "소니a7iii", "a7iii", "a7m3", "a7mark3"),
    "Sony a7 IV": ("sonya7iv", "소니a7iv", "a7iv", "a7m4", "a7mark4"),
    "Sony a7 V": ("sonya7v", "소니a7v", "a7v", "a7m5", "a7mark5"),
    "Sony a7C II": ("sonya7cii", "소니a7cii", "a7cii", "a7c2"),
    "Sony a7CR": ("sonya7cr", "소니a7cr", "a7cr"),
    "Sony a7R V": ("sonya7rv", "소니a7rv", "a7rv", "a7r5", "ilce7rm5"),
    "Sony a7R VI": ("sonya7rvi", "소니a7rvi", "a7rvi", "a7r6", "ilce7rm6"),
    "Panasonic GH7": ("panasonicgh7", "파나소닉gh7", "lumixgh7", "루믹스gh7", "gh7"),
    "Panasonic S1R II": ("panasonics1rii", "파나소닉s1rii", "lumixs1rii", "s1r2"),
    "Panasonic S5 II": ("panasonics5ii", "파나소닉s5ii", "lumixs5ii", "s5ii", "s5m2"),
    "Panasonic S5 IIX": ("panasonics5iix", "파나소닉s5iix", "lumixs5iix", "s5iix", "s5m2x"),
    "Panasonic S9": ("panasonics9", "파나소닉s9", "lumixs9", "루믹스s9"),
    "Insta360 Ace Pro 2": ("insta360acepro2", "인스타360acepro2", "에이스프로2"),
    "Insta360 GO 3S": ("insta360go3s", "인스타360go3s", "go3s"),
    "Insta360 GO Ultra": ("insta360goultra", "인스타360고울트라", "goultra"),
    "Canon PowerShot V1": ("canonpowershotv1", "캐논powershotv1", "캐논파워샷v1", "powershotv1"),
    "Canon R1": ("canonr1", "캐논r1"),
    "Canon R10": ("canonr10", "캐논r10"),
    "Canon R3": ("canonr3", "캐논r3"),
    "Canon R5 Mark II": ("canonr5markii", "캐논r5markii", "캐논r5m2", "eosr5markii", "r5m2"),
    "Canon R6 Mark II": ("canonr6markii", "캐논r6markii", "캐논r6m2", "eosr6markii", "r6m2"),
    "Canon R6 Mark III": ("canonr6markiii", "캐논r6markiii", "캐논r6m3", "eosr6markiii", "r6m3"),
    "Canon R7": ("canonr7", "캐논r7"),
    "Canon R8": ("canonr8", "캐논r8"),
    "Nikon Zf": ("nikonzf", "니콘zf"),
    "Fujifilm X-E5": ("fujifilmxe5", "후지필름xe5", "후지xe5", "xe5"),
    "Fujifilm X-H2S": ("fujifilmxh2s", "후지필름xh2s", "후지xh2s", "xh2s"),
    "Fujifilm X-M5": ("fujifilmxm5", "후지필름xm5", "후지xm5", "xm5"),
    "Fujifilm X-S20": ("fujifilmxs20", "후지필름xs20", "후지xs20", "xs20"),
    "Fujifilm X-T5": ("fujifilmxt5", "후지필름xt5", "후지xt5", "xt5"),
    "Fujifilm X-T50": ("fujifilmxt50", "후지필름xt50", "후지xt50", "xt50"),
    "Fujifilm X100V": ("fujifilmx100v", "후지필름x100v", "후지x100v", "x100v"),
    "Fujifilm X100VI": ("fujifilmx100vi", "후지필름x100vi", "후지x100vi", "x100vi"),
    "Ricoh GR III": ("ricohgriii", "리코griii", "gr3"),
    "Ricoh GR IIIx": ("ricohgriiix", "리코griiix", "gr3x"),
    "Ricoh GR IV": ("ricohgriv", "리코griv", "리코gr4", "gr4"),
    "Sony RX100 VII": ("sonyrx100vii", "소니rx100vii", "rx100vii", "rx100m7"),
    "Panasonic TZ99 / ZS99": ("panasonictz99", "panasoniczs99", "lumixtz99", "lumixzs99", "루믹스tz99", "루믹스zs99", "파나소닉tz99", "파나소닉zs99"),
    "OM System TG-7": ("omsystemtg7", "올림푸스tg7", "toughtg7", "tg7"),
    "GoPro MISSION 1": ("gopromission1", "고프로미션1", "mission1", "미션1"),
    "GoPro MISSION 1 PRO": ("gopromission1pro", "고프로미션1프로", "mission1pro", "미션1프로", "미션1pro", "mission1프로"),
    "GoPro HERO13 Black": ("goprohero13black", "고프로히어로13블랙", "고프로13블랙", "hero13black"),
    "Insta360 X6": ("insta360x6", "인스타360x6"),
    "DJI Mini 5 Pro": ("djimini5pro", "dji미니5프로", "미니5프로"),
    "DJI Air 3S": ("djiair3s", "dji에어3s", "에어3s"),
    "DJI Mavic 4 Pro": ("djimavic4pro", "dji매빅4프로", "매빅4프로"),
    "iPhone 14 Pro": ("iphone14pro", "아이폰14프로"),
    "iPhone 14 Pro Max": ("iphone14promax", "아이폰14프맥", "아이폰14pm", "아이폰14프로맥스"),
    "MacBook Air M4": ("macbookairm4", "맥북에어m4"),
    "MacBook Pro M4 Pro": ("macbookprom4pro", "맥북프로m4pro", "맥북프로m4프로"),
    "MacBook Pro M4 Max": ("macbookprom4max", "맥북프로m4max", "맥북프로m4맥스"),
    "Apple Watch Series 10": ("applewatchseries10", "applewatch10", "애플워치시리즈10", "애플워치10"),
    "Apple Watch Ultra 2": ("applewatchultra2", "애플워치울트라2"),
    "AirPods 4": ("airpods4", "에어팟4"),
    "AirPods Pro 2": ("airpodspro2", "에어팟프로2", "에어팟pro2"),
    "AirPods Pro 3": ("airpodspro3", "에어팟프로3", "에어팟pro3"),
    "AirPods Max": ("airpodsmax", "에어팟맥스"),
    "iPad Pro M4": ("ipadprom4", "아이패드프로m4", "아이패드prom4", "아이패드프로7세대"),
    "iPad Air M3": ("ipadairm3", "아이패드에어m3", "아이패드에어7세대"),
    "iPad mini 7": ("ipadmini7", "아이패드미니7"),
    "Apple Watch Series 11": ("applewatchseries11", "applewatch11", "애플워치시리즈11", "애플워치11"),
    "Apple Watch Ultra 3": ("applewatchultra3", "애플워치울트라3"),
    "Mac mini M4": ("macminim4", "맥미니m4"),
    "Galaxy Watch 8": ("galaxywatch8", "갤럭시워치8"),
    "Galaxy Watch 8 Classic": ("galaxywatch8classic", "갤럭시워치8클래식", "워치8클래식"),
    "Galaxy Tab S10": ("galaxytabs10", "갤럭시탭s10", "탭s10"),
    "Galaxy Tab S10+": ("galaxytabs10+", "galaxytabs10plus", "갤럭시탭s10+", "갤럭시탭s10플러스", "탭s10+", "탭s10플러스", "탭s10plus"),
    "Galaxy Tab S10 Ultra": ("galaxytabs10ultra", "갤럭시탭s10울트라", "탭s10울트라", "탭s10ultra"),
    "Sony WH-1000XM5": ("wh1000xm5",),
    "Sony WH-1000XM6": ("wh1000xm6",),
    "Sony WF-1000XM5": ("wf1000xm5",),
    "Bose QC Ultra Headphones": ("qc울트라헤드폰", "qcultraheadphones", "qc울트라헤드셋", "quietcomfortultraheadphones", "콰이어트컴포트울트라헤드폰"),
    "Nintendo Switch 2": ("switch2", "스위치2", "닌텐도스위치2"),
    "PlayStation 5": ("playstation5", "ps5", "플스5", "플레이스테이션5"),
    "PlayStation 5 Pro": ("playstation5pro", "ps5pro", "ps5프로", "플스5프로", "플스5pro", "플레이스테이션5프로", "플레이스테이션5pro"),
    "Steam Deck OLED": ("steamdeckoled", "스팀덱oled"),
    "Meta Quest 3": ("metaquest3", "메타퀘스트3", "퀘스트3", "quest3"),
    "AirPods 4 ANC": ("airpods4anc", "에어팟4anc", "에어팟4노이즈캔슬링", "에어팟4노캔", "에어팟4액티브노이즈캔슬링"),
    "Galaxy Z Flip6": ("galaxyzflip6", "갤럭시z플립6", "갤럭시플립6", "zflip6"),
    "Galaxy Z Flip7 FE": ("galaxyzflip7fe", "갤럭시z플립7fe", "갤럭시플립7fe", "zflip7fe", "플립7fe"),
    "Galaxy Z Flip5": ("galaxyzflip5", "갤럭시z플립5", "갤럭시플립5", "zflip5"),
    "Galaxy Z Fold5": ("galaxyzfold5", "갤럭시z폴드5", "갤럭시폴드5", "zfold5"),
    "iPhone 15 Pro Max": ("iphone15promax", "아이폰15프맥", "아이폰15pm", "아이폰15프로맥스", "아이폰15promax"),
    "iPhone 16 Pro Max": ("iphone16promax", "아이폰16프맥", "아이폰16pm", "아이폰16프로맥스", "아이폰16promax"),
    "iPhone 17 Pro Max": ("iphone17promax", "아이폰17프맥", "아이폰17pm", "아이폰17프로맥스", "아이폰17promax"),
    "iPhone 15": ("iphone15", "아이폰15"),
    "iPhone 15 Plus": ("iphone15plus", "아이폰15플러스", "아이폰15plus"),
    "iPhone 16e": ("iphone16e", "아이폰16e"),
    "iPhone 13": ("iphone13", "아이폰13"),
    "iPhone 13 Pro": ("iphone13pro", "아이폰13프로", "아이폰13pro"),
    "iPhone 18 Pro": ("iphone18pro", "아이폰18프로", "아이폰18pro", "iphone18프로"),
    "iPhone 18 Pro Max": ("iphone18promax", "아이폰18프로맥스", "아이폰18프맥", "아이폰18pm", "아이폰18promax", "아이폰18pro맥스", "아이폰18프로max"),
    "iPhone Duo": ("iphoneduo", "아이폰듀오", "아이폰duo"),
    "iPhone 17e": ("iphone17e", "아이폰17e"),
    "iPhone 13 mini": ("iphone13mini", "아이폰13미니", "아이폰13mini"),
    "iPhone 13 Pro Max": ("iphone13promax", "아이폰13프로맥스", "아이폰13프맥", "아이폰13pm", "아이폰13promax"),
    "iPhone 14": ("iphone14", "아이폰14"),
    "Galaxy Z Fold8": ("galaxyzfold8", "갤럭시z폴드8", "폴드8", "zfold8"),
    "Galaxy Z Fold8 Ultra": ("galaxyzfold8ultra", "갤럭시z폴드8울트라", "폴드8울트라", "폴드8ultra", "zfold8ultra"),
    "Galaxy Z Flip8": ("galaxyzflip8", "갤럭시z플립8", "플립8", "zflip8"),
    "iPad Pro M5": ("ipadprom5", "아이패드프로m5", "아이패드prom5", "아이패드프로8세대"),
    "iPad Air M4": ("ipadairm4", "아이패드에어m4", "아이패드에어8세대"),
    "iPad A16": ("ipada16", "아이패드a16", "아이패드11세대", "ipad11세대"),
    "iPad mini 8": ("ipadmini8", "아이패드미니8", "아이패드mini8"),
    "Galaxy Tab S11": ("galaxytabs11", "갤럭시탭s11", "탭s11"),
    "Galaxy Tab S11 Ultra": ("galaxytabs11ultra", "갤럭시탭s11울트라", "탭s11울트라", "탭s11ultra"),
    "Galaxy Tab S12 Ultra": ("galaxytabs12ultra", "갤럭시탭s12울트라", "탭s12울트라", "탭s12ultra"),
    "Galaxy Tab S10 FE": ("galaxytabs10fe", "갤럭시탭s10fe", "탭s10fe"),
    "MacBook Air M5": ("macbookairm5", "맥북에어m5"),
    "MacBook Pro M5": ("macbookprom5", "맥북프로m5"),
    "MacBook Pro M4": ("macbookprom4", "맥북프로m4"),
    "MacBook Air M2": ("macbookairm2", "맥북에어m2"),
    "MacBook Air M1": ("macbookairm1", "맥북에어m1"),
    "MacBook Neo": ("macbookneo", "맥북네오", "맥북neo"),
    "Sony ZV-E10 II": ("sonyzve10ii", "소니zve10ii", "zve10ii", "zve10m2", "zve10mark2", "zve10markii", "zve10마크2"),
    "Sony FX30": ("sonyfx30", "소니fx30", "fx30"),
    "Canon EOS R50": ("canoneosr50", "캐논r50", "eosr50", "캐논eosr50", "canonr50"),
    "Insta360 X5": ("insta360x5", "인스타360x5"),
    "Insta360 X4": ("insta360x4", "인스타360x4"),
    "Galaxy Buds4 Pro": ("galaxybuds4pro", "갤럭시버즈4프로", "버즈4프로", "버즈4pro", "buds4pro"),
    "Galaxy Buds3 Pro": ("galaxybuds3pro", "갤럭시버즈3프로", "버즈3프로", "버즈3pro", "buds3pro"),
    "Sony WF-1000XM6": ("sonywf1000xm6", "소니wf1000xm6", "wf1000xm6"),
    "AirPods Max 2": ("airpodsmax2", "에어팟맥스2", "에어팟max2"),
    "Apple Watch Series 12": ("applewatchseries12", "애플워치12", "애플워치시리즈12", "applewatch12"),
    "Apple Watch Ultra 4": ("applewatchultra4", "애플워치울트라4"),
    "Apple Watch SE 3": ("applewatchse3", "애플워치se3", "애플워치에스이3"),
    "Galaxy Watch 9": ("galaxywatch9", "갤럭시워치9"),
    "Galaxy Watch 7": ("galaxywatch7", "갤럭시워치7"),
    "Galaxy Watch Ultra": ("galaxywatchultra", "갤럭시워치울트라"),
    "Galaxy Watch Ultra 2": ("galaxywatchultra2", "갤럭시워치울트라2"),
    "Nintendo Switch OLED": ("nintendoswitcholed", "닌텐도스위치oled", "스위치oled", "switcholed", "스위치올레드"),
    "Nintendo Switch Lite": ("nintendoswitchlite", "닌텐도스위치라이트", "스위치라이트", "스위치lite", "switchlite"),
    "ROG Ally X": ("rogallyx", "로그앨라이x", "로그얼라이x", "로그알리x"),
    "ROG Xbox Ally X": ("rogxboxallyx", "xboxallyx", "엑스박스앨라이x", "엑박앨라이x"),
    "Steam Deck LCD": ("steamdecklcd", "스팀덱lcd", "스팀덱", "steamdeck"),
    "RTX 5060 Ti": ("rtx5060ti",),
    "RX 9070 XT": ("rx9070xt",),
    "RTX 4080 Super": ("rtx4080super", "rtx4080슈퍼"),
    "RTX 4070 Ti": ("rtx4070ti",),
    "RTX 4060 Ti": ("rtx4060ti",),
    "RTX 4060": ("rtx4060",),
    "RTX 3070": ("rtx3070",),
    "RTX 3060 Ti": ("rtx3060ti",),
    "RTX 3060": ("rtx3060",),
}

MODEL_CONFLICTS = {
    "Osmo Pocket 4": ("pocket4p", "포켓4p"),
    "iPhone 16": ("iphone16pro", "아이폰16프로", "아이폰16pro", "iphone16plus", "아이폰16플러스", "아이폰16plus", "iphone16e", "아이폰16e"),
    "iPhone 15 Pro": ("iphone15promax", "아이폰15프로맥스", "아이폰15promax", "15프맥", "15pm"),
    "iPhone 16 Pro": ("iphone16promax", "아이폰16프로맥스", "아이폰16promax", "16프맥", "16pm"),
    "iPhone 17": ("17에어", "17air", "iphone17pro", "아이폰17프로", "아이폰17pro", "iphone17plus", "아이폰17플러스", "아이폰17plus", "iphone17e", "아이폰17e"),
    "iPhone 17 Pro": ("iphone17promax", "아이폰17프로맥스", "아이폰17promax", "17프맥", "17pm"),
    "Canon PowerShot V1": ("powershotv10", "파워샷v10"),
    "Canon R1": ("canonr10", "캐논r10"),
    "Nikon Zf": ("nikonzfc", "니콘zfc"),
    "Sony FX3": ("fx30",),
    "Fujifilm X-E5": ("xe4",),
    "Fujifilm X-M5": ("xt30",),
    "Sony a7 III": ("a7rii", "a7riii"),
    "Sony a7 IV": ("a7riv",),
    "Panasonic S5 II": ("s5iix", "s5m2x"),
    "Fujifilm X100V": ("x100vi",),
    "Ricoh GR III": ("griiix", "gr3x"),
    "Ricoh GR IV": ("grivhdf", "gr4hdf", "grii", "gr3"),
    "GoPro MISSION 1": ("mission1pro", "미션1프로", "mission1프로", "미션1pro"),
    "Sony a7R V": ("a7rvi",),
    "Fujifilm X-T5": ("xt50",),
    "Canon EOS R50": ("r50v",),
    "Galaxy Z Fold8": ("울트라", "ultra"),
    "Galaxy Z Flip8": ("flip8fe", "플립8fe"),
    "Galaxy Tab S11": ("울트라", "ultra", "s11+", "s11fe", "s11plus", "s11플러스"),
    "Galaxy Tab S10 FE": ("fe+", "feplus", "fe플러스"),
    "ROG Ally X": ("xbox", "엑박", "엑스박스"),
    "Steam Deck LCD": ("oled", "올레드"),
    "MacBook Pro M4": ("m4max", "m4맥스", "m4pro", "m4프로"),
    "MacBook Pro M5": ("m5max", "m5맥스", "m5pro", "m5프로"),
    "iPhone 14": ("14pro", "14프로", "14플러스", "14plus", "14+"),
    "iPhone 18 Pro": ("맥스", "max", "18pm", "18프맥"),
    "iPhone 14 Pro": ("iphone14promax", "아이폰14프로맥스", "아이폰14promax", "14프맥", "14pm"),
    "MacBook Air M4": ("macbookprom4", "맥북프로m4"),
    "MacBook Pro M4 Pro": ("m4max", "m4맥스"),
    "MacBook Pro M4 Max": ("m4pro", "m4프로"),
    "Apple Watch Series 10": ("ultra", "울트라"),
    "Galaxy Z Flip7": ("flip7fe", "플립7fe"),
    "Apple Watch Series 11": ("ultra", "울트라"),
    "Galaxy Watch 8": ("classic", "클래식"),
    "Galaxy Tab S10": ("s10lite", "s10라이트", "s10+", "s10plus", "s10플러스", "s10울트라", "s10ultra", "s10fe"),
    "Bose QC Ultra Headphones": ("이어버드", "earbuds"),
    "Nintendo Switch 2": ("스위치2개",),
    "PlayStation 5": ("playstation5pro", "ps5pro", "ps5프로", "플스5프로", "플스5pro", "플레이스테이션5프로", "플레이스테이션5pro"),
    "Meta Quest 3": ("퀘스트3s", "quest3s"),
    "iPhone 15": ("iphone15pro", "아이폰15프로", "아이폰15pro", "iphone15plus", "아이폰15플러스", "아이폰15plus"),
    "iPhone 13": ("iphone13pro", "아이폰13프로", "아이폰13pro", "iphone13mini", "아이폰13미니", "아이폰13mini"),
    "iPhone 13 Pro": ("iphone13promax", "아이폰13프로맥스", "아이폰13promax", "13프맥", "13pm"),
}

# 고장 계열(DEFECT)은 버리지 않고 모델마다 "고장·파손" 칸으로 모은다. 여기는 매물이 아니거나 본체가 아닌 글이다.
BLOCKED = re.compile(
    r"[\[(]\s*(?:구매|구입)\s*[\])]|(?:구매|구입)\s*(?:합니다|하고\s*싶|해\s*봅니다|해요|원합니다)|"
    r"교신|추가금\s*드려|→|사기\s*(?:조심|주의|꾼)|번호\s*이동|신규\s*가입|기기\s*변경|기변\s*(?:특가|할인|조건|개통)|선약|공시\s*지원|요금제\s*조건|재고\s*정리|선착순\s*한정\s*판매|"
    r"헤[드어]\s*밴드|매직\s*키보드|(?:배터리|세로)\s*그립|하우징|노티캠|필터\s*세트|액션\s*팟|포토\s*프린터|"
    r"포탈|포털|portal|vr\s*2|[콜컬]렉터|브레이서\s*box|망원\s*렌즈\s*키트|공\s*박스|핫토이|피규어|"
    r"삽니다|구매\s*글|구입\s*원|구해|구함|구합니다|매입|최고가|대여|렌탈|교환원함|"
    r"박스\s*만|박스\s*단품|빈\s*박스|케이스|(?<!후지)필름|보호유리|"
    r"배터리\s*(단품|만)|충전기\s*(단품|만)|스트랩|마운트|커버|모형|목업|"
    r"완본체|데스크탑|게이밍\s*(컴퓨터|pc)|조립\s*pc|교환|"
    r"케이지|뷰파인더|메인보드|레노버|리전\d|레이저\s*블레이드",
    re.IGNORECASE,
)

DEFECT_VARIANT = "고장·파손"
UNKNOWN_CAPACITY_VARIANT = "용량 미확인"
CAPACITIES = {"64GB", "128GB", "256GB", "512GB", "1TB", "2TB"}
DEFECT_MIN_PRICE_KRW = 100_000
# 에어팟은 중고가가 낮아 5만 원부터 본다(검색어 설정의 min_price_krw와 같다).
AIRPODS_MIN_PRICE_KRW = 50_000
# 이어폰은 한쪽 유닛·케이스만 파는 글이 많다.
EARBUD_PART = re.compile(r"왼쪽|오른쪽|좌측|우측|한쪽|유닛|본체|케이스\s*만|충전\s*케이스\s*(?:단품|만)|(?<![a-z])[lr]\s*(?:단품|만)|이어팁", re.IGNORECASE)
# 작동 불가·전원 불량처럼 정상 시세가 아닌 글을 알아보는 말. "불량 없음", "무불량"은 정상 글이라 뺀다.
DEFECT_EXTRA = (
    r"부품\s*(?:기기|목적|처리)|부품으로\s*(?:판매|팝니다|사용|쓰)|작동\s*(?:안|불가|불능|불량)|동작\s*(?:안|불가|불능|불량)|"
    r"전원\s*(?:안\s*(?:켜|됨|들어|돼|되)|불가|불량)|안\s*켜(?:짐|져)|켜지지\s*않|부팅\s*(?:안|불가|불량)|먹통|"
    r"화면\s*(?:나감|안\s*나옴)|잠금|(?:아이클라우드|icloud|mdm)\s*(?:락|lock)|내부\s*(?:화면\s*)?(?:x|불량)|"
    r"화면\s*멍|멍\s*있|(?:액정|화면|세로|가로)\s*줄|하자\s*(?:있|조금)"
)
# 제목에서만 보는 말. 본문에는 "초기불량 7일 이내 교환" 같은 안내문이 흔해서 쓰지 않는다.
DEFECT_TITLE_ONLY = r"|(?<!무)(?<!초기)불량(?!\s*(?:없|x|제로|확인|체크|검수|테스트|검사))|(?<!무)크랙(?!\s*(?:없|x))"
DEFECT = re.compile(
    r"부품용|수리용|고장|파손|액정\s*(?:불량|깨짐|깨졌)|화면\s*깨|(?<!무)번인|(?<!무)잔상|"
    r"터치\s*(?:불가|불량|안\s*됨)|침수|페이스\s*아이디\s*(?:불량|불가|안\s*됨)|lcd\s*멍|액정\s*멍|" + DEFECT_EXTRA + DEFECT_TITLE_ONLY,
    re.IGNORECASE,
)
# 본문은 업자 안내문("파손 시 환불 불가", "침수폰 취급 안 함")과 부정("잔상 없음", "무잔상")이 흔하다.
# 안내문은 문장 단위로, 부정 표현은 해당 증상 바로 옆에서만 확인한다.
BODY_DEFECT = re.compile(
    r"부품용|수리용|(?<!잔)고장|파손|깨짐|깨져|깨졌|실금|(?<!무)잔상|(?<!무)번인|침수|"
    r"터치\s*(?:불가|불량|안\s*됨)|페이스\s*아이디\s*(?:불량|불가|안\s*됨)|lcd\s*멍|액정\s*멍|" + DEFECT_EXTRA,
    re.IGNORECASE,
)
BODY_NOT_ABOUT_ITEM = re.compile(
    r"a/?s|면책|환불|반품|교환|보상|보증|과실|부주의|매입|취급|일절|테스트|등급|"
    r"급\s*[:：]|있거나|이력|여부|경우|※|픽셀",
    re.IGNORECASE,
)
BODY_SENTENCE = re.compile(r"[\n.!?,;]|\s{2,}")
BODY_CAPACITY = re.compile(r"(?<!\d)(?:64|128|256|512)\s*(?:gb|기가|g)(?![a-z0-9])|(?<!\d)[12]\s*(?:tb|테라)(?![a-z0-9])", re.IGNORECASE)


DENIED_DEFECT = re.compile(
    r"(?:고장|파손|잔상|번인|멍|하자|잠금|불량|침수|크랙|깨짐|실금|줄)\s*(?:이력|현상)?\s*(?:이|은|는|도|가)?\s*[:：]?\s*"
    r"(?:전혀\s*)?(?:없|x(?![a-z])|무|無|❌|해제)|파손\s*보험|(?:무|노)\s*(?:잔상|번인|파손|고장)", re.I,
)


def mentions_defect(text: str, body: bool = False) -> bool:
    pattern = BODY_DEFECT if body else DEFECT
    for sentence in BODY_SENTENCE.split(text) if body else [text]:
        if body and BODY_NOT_ABOUT_ITEM.search(sentence):
            continue
        for match in pattern.finditer(sentence):
            if not any(m.start() < match.end() and m.end() > match.start() for m in DENIED_DEFECT.finditer(sentence)):
                return True
    return False


def body_capacity(description: str) -> str | None:
    """본문에 용량이 한 가지만 적혀 있을 때만 믿는다. 여러 개면 업자 재고 목록일 수 있다."""
    found = {capacity(match.group(0)) for match in BODY_CAPACITY.finditer(description)}
    found.discard(None)
    return found.pop() if len(found) == 1 else None


def compact(value: str) -> str:
    return re.sub(r"[^0-9a-z가-힣+]", "", value.casefold())


GPU_BLOCKED = re.compile(
    r"(?:\d{4}|ti|xt|super|슈퍼)\s*급|성능|동급|=\s*(?:rtx|rx)|대체|노트북|게이밍\s*노트|랩탑|laptop|notebook|mobile\s*gpu|"
    r"타이탄|flow\s*z13|xg\s*mobile|ultra\s*9|i[79](?![a-z])|hx|조립\s*pc|컴퓨터\s*본체|본체\s*\+|모니터\s*포함", re.I,
)
GPU_VRAM = re.compile(r"(?<!\d)(\d{1,2})\s*(?:gb|기가|g)(?![a-z])", re.I)


def model_matches(model: str, title: str) -> bool:
    text = re.sub(r"(?:삼성|애플|samsung|apple)?(?:케어|care)(?:플러스|plus|\+)|(?:lg)?(?:유플러스|u\+)", "", compact(title))
    if model.startswith(("RTX ", "RX ")):
        if GPU_BLOCKED.search(title):
            return False
        chips = re.findall(r"(?:rtx|rx)\d{4}(?:ti)?(?:super|xt)?", text.replace("슈퍼", "super"))
        return set(chips) == {compact(model)}
    if model.startswith("Galaxy S"):
        number = re.search(r"s\d+", model.casefold()).group()
        if not re.search(rf"(?:galaxy|(?<![a-z0-9]))s\s*{number[1:]}(?!\d)", title, re.I) or "탭" in text or "tab" in text:
            return False
        suffixes = {"Ultra": ("ultra", "울트라", "u"), "Edge": ("edge", "엣지"), "FE": ("fe",), "+": ("+", "plus", "플러스")}
        wanted = next((key for key in suffixes if key in model), None)
        present = next((key for key, words in suffixes.items() if any(number + word in text for word in words)), None)
        return wanted == present
    if model == "Fujifilm X-M5" and re.search(r"이어폰|헤드폰|헤드셋|소니|sony|wf|wh", text):
        return False
    if model in {"Fujifilm X-M5", "Fujifilm X100V", "Fujifilm X100VI", "OM System TG-7"}:
        token = ALIASES[model][-1]
        token_pattern = r"[\s-]*".join(token)
        if not re.search(rf"(?:fujifilm|omsystem|tough|(?<![a-z0-9])){token_pattern}(?![a-z0-9])", title, re.I):
            return False
    if model == "Sony ZV-E10 II":
        return bool(re.search(r"zv[\s-]*e10[\s-]*(?:ii|2|m2|mark\s*(?:ii|2)|마크\s*2)(?![a-z0-9])", title, re.I))
    if model == "Sony a7R VI" and re.search(r"a7r(?:5|v(?!i))|7rm5", text):
        return False
    if model in {"AirPods Max", "AirPods Max 2"}:
        if not re.search(r"(?:에어팟|airpods)(?:맥스|max)", text):
            return False
        second = re.search(r"(?:맥스|max)\s*2(?!\d)", title, re.I)
        return bool(second) == model.endswith(" 2")
    if model.startswith("AirPods 4"):
        anc = re.search(r"anc|노캔|노이즈캔슬링|액티브", text) and not re.search(r"(?:anc|노캔|노이즈캔슬링)(?:x|미지원|없)|일반", text)
        return ("에어팟4" in text or "airpods4" in text) and bool(anc) == model.endswith("ANC")
    if model.startswith(("MacBook", "iPad")):
        text = re.sub(r"(프로|에어|air|pro)(?:11|13|14|15|16)(?:인치|형)?(?=m\d)", r"\1", text)
    if model.startswith("iPhone ") and "Pro Max" not in model:
        number = re.search(r"\d+", model)
        # "아이폰16 프맥", "16pm"은 Pro Max 약칭이다.
        if number and re.search(rf"(?<!\d){number.group()}(?:프맥|pm(?![a-z]))", text):
            return False
    aliases = ALIASES.get(model, (compact(model),))
    if not any(alias in text for alias in aliases):
        return False
    if model.startswith("Galaxy Watch Ultra"):
        return bool(re.search(r"(?:울트라|ultra)\s*2(?!\d)", title, re.I)) == model.endswith(" 2")
    if model == "Fujifilm X100VI" and re.search(r"x100v(?!i)", text):
        return False
    if model == "Sony a7C II" and re.search(r"a7c(?!2|ii|r)", text):
        return False
    return not any(word in text for word in MODEL_CONFLICTS.get(model, ()))


def capacity(title: str) -> str | None:
    text = title.casefold()
    match = re.search(r"(?<!\d)([12])\s*(?:tb|테라|t)(?![a-z0-9])", text)
    if match:
        return f"{match.group(1)}TB"
    match = re.search(r"(?<!\d)(64|128|256|512)\s*(?:gb|기가|g)?(?!\d)", text)
    return f"{match.group(1)}GB" if match else None


def choose_variant(model: str, variants: list[str], title: str) -> str | None:
    if all(value in CAPACITIES for value in variants):
        found = capacity(title)
        if found is None and len(variants) == 1:
            return variants[0]
        return found if found in variants else None
    if model.startswith(("RTX ", "RX ")):
        found = {f"{value}GB" for value in GPU_VRAM.findall(title)}
        if found:
            return next(iter(found)) if len(found) == 1 and found.issubset(variants) else None
        if model == "RTX 3080":
            return "10GB"
        return variants[0] if len(variants) == 1 else None
    if len(variants) == 1:
        return variants[0]
    text = compact(title)
    if model.startswith("Osmo Action"):
        if "어드벤처" in text or "어드밴처" in text or "adventure" in text:
            return "어드벤처"
        if "강화" in text:
            return "강화"
        return "스탠다드/본체"
    if model.startswith("Osmo Pocket"):
        if "크리에이터" in text or "creator" in text:
            return "크리에이터"
        if "브이로그" in text or "vlog" in text or "풀세트" in text or "세트" in text:
            return "브이로그/세트"
        return "스탠다드"
    if model.startswith("DJI ") and set(variants) == {"스탠다드", "플라이 모어"}:
        return "플라이 모어" if re.search(r"플라이\s*모어|fly\s*more|콤보|combo", title, re.IGNORECASE) else "스탠다드"
    if model.startswith("iPad"):
        # "11인치", "13형"처럼 단위가 붙은 크기를 먼저 보고, 없으면 모델명을 뺀 제목에서 11·13을 찾는다.
        found = set(re.findall(r"(?<!\d)(11|13)\s*(?:인치|형|in|\")", title, re.IGNORECASE))
        if not found:
            rest = compact(title).replace("m4", "").replace("m3", "")
            found = {value for value in ("11", "13") if value in rest}
        size = f"{found.pop()}인치" if len(found) == 1 else None
        return size if size in variants else None
    if model == "Mac mini M4":
        return "M4 Pro" if re.search(r"m4\s*(?:pro|프로)", title, re.IGNORECASE) else "M4"
    if model.startswith("PlayStation 5") and set(variants) == {"디스크", "디지털"}:
        return "디지털" if re.search(r"디지털|digital", title, re.IGNORECASE) else "디스크"
    if model.startswith("MacBook"):
        sizes = re.findall(r'(?<!\d)(13|14|15|16)\s*(?:인치|형|in|")', title, re.I)
        if not sizes:
            sizes = re.findall(r"(?<!\d)(13|14|15|16)(?!\d|\s*(?:g|기가|램))", title, re.I)
        found = {f"{size}인치" for size in sizes}.intersection(variants)
        return found.pop() if len(found) == 1 else None
    if model.startswith("Galaxy Watch"):
        size = re.search(r"(?<!\d)(40|44)\s*(?:mm|미리)?(?!\d)", title, re.I)
        return f"{size.group(1)}mm" if size else None
    if model.startswith(("Apple Watch Series", "Apple Watch SE")):
        if "셀룰러" in variants and re.search(r"cellular|셀룰러|lte", text):
            return "셀룰러"
        text = compact(title)
        size = next((value for value in ("40", "42", "44", "46") if value in text), None)
        if not size:
            return None
        network = "Cellular" if any(value in text for value in ("cellular", "셀룰러", "lte")) else "GPS"
        variant = f"{size}mm {network}"
        return variant if variant in variants else None
    return variants[0]


def minimum_price(product: dict) -> int:
    model = product["model"]
    if model in {"Galaxy Buds3 Pro", "Galaxy Buds4 Pro", "Galaxy Watch 7"}:
        return 50_000
    if model == "Nintendo Switch Lite":
        return 80_000
    if model.startswith("AirPods"):
        return AIRPODS_MIN_PRICE_KRW
    if product["variant"] == DEFECT_VARIANT:
        return DEFECT_MIN_PRICE_KRW
    if model in {"Nintendo Switch 2", "PlayStation 5", "Steam Deck OLED", "Mac mini M4"}:
        return 300_000
    if model == "PlayStation 5 Pro":
        return 500_000
    if model in {"Sony WF-1000XM5", "Meta Quest 3"}:
        return 100_000
    if model.startswith(("RTX ", "RX ")):
        return {
            "RTX 3060": 100_000, "RTX 3060 Ti": 120_000, "RTX 3070": 150_000,
            "RTX 4060": 150_000, "RTX 4060 Ti": 200_000, "RTX 4070 Ti": 500_000,
            "RTX 4080 Super": 800_000, "RTX 5060 Ti": 300_000, "RX 9070 XT": 500_000,
            "RTX 3080": 300_000, "RTX 3080 Ti": 400_000, "RTX 3090": 500_000,
            "RTX 4080": 800_000, "RTX 4090": 1_500_000, "RTX 5060": 300_000,
            "RTX 5070": 600_000, "RTX 5080": 1_200_000, "RTX 5090": 2_000_000,
            "RTX 4070": 400_000, "RTX 4070 Super": 500_000, "RTX 4070 Ti Super": 650_000, "RTX 5070 Ti": 800_000,
        }[model]
    if model in {"MacBook Air M1", "MacBook Air M2", "MacBook Neo"}:
        return 200_000
    if model.startswith("MacBook"):
        return 700_000
    if model in {"Sony WF-1000XM6", "Apple Watch SE 3", "Galaxy Watch 9", "Nintendo Switch OLED", "Steam Deck LCD", "iPhone 13 mini"}:
        return 100_000
    if model.startswith("DJI Mini"):
        return 500_000
    if model.startswith("DJI Air"):
        return 700_000
    if model.startswith("DJI Mavic"):
        return 1_500_000
    if model in {"Ricoh GR IV", "Sony RX100 VII"}:
        return 500_000
    if model in {"Panasonic TZ99 / ZS99", "OM System TG-7", "Insta360 X6"}:
        return 300_000
    if model.startswith("GoPro MISSION"):
        return 350_000
    if model == "GoPro HERO13 Black":
        return 200_000
    return {
        "NVIDIA": 150_000,
        "DJI": 100_000,
        "Samsung": 150_000,
        "Apple": 150_000,
        "Insta360": 80_000,
    }.get(product["brand"], 150_000)


def blocked_title(model: str, title: str) -> bool:
    if BLOCKED.search(title):
        return True
    text = compact(title)
    if re.search(r"(?:구매|구입)$", text) and not re.search(
        r"(?:정품|공홈|공식홈페이지|매장|스토어|[0-9](?:년|월|일|월말|월초))(?:구매|구입)$", text
    ):
        return True
    if text.endswith("박스") and not text.endswith(("풀박스", "미개봉박스", "+박스", "원박스", "정품박스")):
        return True
    if re.search(r"악세사리|액세서리", text):
        # 본체와 함께 증정/추가되는 구성("본체+액세서리", "액세서리 증정", "256GB + 액세서리")은 허용하고 단품/세트 액세서리만 차단한다.
        if not re.search(r"\+(?:추가)?(?:악세사리|액세서리)|(?:악세사리|액세서리)(?:증정|포함|서비스)|(?:본체|자급제|\d+(?:gb|tb|기가|테라|mm)).*(?:\+|증정|포함).*(?:악세사리|액세서리)", text):
            return True
    if re.search(r"s펜|에스펜|애플펜[슬스]", text) and not re.search(r"포함|세트|같이|본체\+|\+(?:s펜|에스펜|애플펜)", text):
        return True
    if model.startswith(("AirPods", "Sony WF", "Galaxy Buds")) and not model.startswith("AirPods Max"):
        if re.search(r"한쪽|왼쪽|오른쪽|좌측|우측|본체만|이어팁", text):
            return True
        if EARBUD_PART.search(title) and not re.search(r"양쪽|유닛포함|풀구성|미개봉|완제품", text):
            return True
    if model.startswith(("Nintendo", "PlayStation")):
        if re.search(
            r"타이틀|게임(?:팩|cd|칩|디스크)|아미보|칩(?:만|단품)|파이널판타지|스파이더맨|몬스터헌터|엘든링|갓오브워", text
        ):
            return True
        if "한정판" in text and "본체" not in text:
            return True
    return False


def is_title_valid_for_catalog_item(model_name: str, variant_name: str, title: str | None) -> bool:
    """본문이 남아 있지 않은 과거 매물은 제목에서 확실히 틀린 경우만 제외한다."""
    if not title or not title.strip():
        return True
    if not model_matches(model_name, title):
        return False
    return _title_matches_variant(model_name, variant_name, title)


def _title_matches_variant(model_name: str, variant_name: str, title: str, body_defect: bool = False) -> bool:
    if blocked_title(model_name, title):
        return False
    damaged = body_defect or mentions_defect(title)
    if damaged and variant_name != DEFECT_VARIANT:
        return False
    if variant_name == DEFECT_VARIANT and not damaged:
        if DENIED_DEFECT.search(title) or re.search(r"케어\s*플러스|애케플", title):
            return False
    if model_name.startswith(("RTX ", "RX ")) and variant_name != DEFECT_VARIANT:
        mentioned = {f"{value}GB" for value in GPU_VRAM.findall(title)}
        if mentioned and mentioned != {variant_name}:
            return False
    if model_name == "Ricoh GR III" and "hdf" in title.casefold():
        return False
    if model_name.startswith("Insta360") and re.search(r"렌즈|그립", title) and not re.search(r"본체|카메라", title):
        return False
    if variant_name in {"Body", "바디", "본체", "일반형"} and re.search(
        r"렌즈|\d{2,3}[-~]\d{2,3}|\d+\s*(mm|미리)|올인원\s*세트", title, re.IGNORECASE
    ):
        return False
    return True


def comparable(product: dict, title: str, description: str | None, price: int) -> bool:
    if price < minimum_price(product):
        return False
    if product["model"].startswith(("RTX ", "RX ")) and description and GPU_BLOCKED.search(description):
        return False
    if not model_matches(product["model"], title):
        return False
    body_defect = bool(description and mentions_defect(description, body=True))
    return _title_matches_variant(product["model"], product["variant"], title, body_defect)


def title_model(title: str, models: list[str]) -> str | None:
    """검색어와 다른 모델 글(예: "아이폰 16" 검색에 나온 16 프로)은 버리지 않고 맞는 모델로 옮긴다."""
    hits = sorted((model for model in models if model_matches(model, title)), key=len, reverse=True)
    if not hits or (len(hits) > 1 and len(hits[0]) == len(hits[1])):
        return None
    return hits[0]


def classify(
    query_model: str, title: str, description: str | None, price: int,
    products_by_model: dict[str, list[dict]],
) -> dict | None:
    model = query_model if query_model in products_by_model and model_matches(query_model, title) else title_model(title, list(products_by_model))
    if model is None:
        return None
    by_variant = {product["variant"]: product for product in products_by_model[model]}
    if mentions_defect(title) or (description and mentions_defect(description, body=True)):
        product = by_variant.get(DEFECT_VARIANT)
    else:
        variants = [value for value in by_variant if value not in {DEFECT_VARIANT, UNKNOWN_CAPACITY_VARIANT}]
        variant = choose_variant(model, variants, title)
        if variant is None and description and all(value in CAPACITIES for value in variants):
            found = body_capacity(description)
            variant = found if found in variants else None
        if variant is None and UNKNOWN_CAPACITY_VARIANT in by_variant:
            variant = UNKNOWN_CAPACITY_VARIANT
        product = by_variant.get(variant)
    if product is None or not comparable(product, title, description, price):
        return None
    return product


def record(product: dict, marketplace: str, item: dict, state: str, fetched_at: str) -> dict:
    timestamp = item.get("updated_at") if marketplace == "bunjang" else item.get("sorted_at")
    external_id = item.get("product_id") if marketplace == "bunjang" else item.get("sequence")
    result = {
        "marketplace": marketplace,
        "external_listing_id": str(external_id),
        "brand": product["brand"],
        "model": product["model"],
        "variant": product["variant"],
        "seller_external_id": str(item["seller_id"]) if item.get("seller_id") is not None else None,
        "seller_name": item.get("seller_name"),
        "title": item["title"],
        "listing_url": item["listing_url"],
        "price_krw": int(item["price_krw"]),
        "state": state,
        "listed_at": None,
        "updated_at": timestamp if state == "active" else None,
        "sold_at": timestamp if state == "sold" else None,
        "is_comparable": True,
        "exclusion_reason": None,
        "raw": {"source_fetched_at": fetched_at, "source_item": item},
    }
    return result


def kst_source_date(value: str | None) -> str | None:
    if not value:
        return None
    return datetime.strptime(value, "%Y-%m-%d %H:%M:%S").replace(tzinfo=KST).isoformat(timespec="seconds")


def record_v2(product: dict, item: dict, fetched_at: str, state: str = "active") -> dict:
    if item["marketplace"] == "joongna":
        updated_at = item.get("updated_at") or kst_source_date((item.get("source_dates") or {}).get("sortDate"))
    else:
        updated_at = item.get("updated_at")
    return {
        "marketplace": item["marketplace"],
        "external_listing_id": str(item["listing_id"]),
        "brand": product["brand"],
        "model": product["model"],
        "variant": product["variant"],
        "seller_external_id": str(item["seller_id"]) if item.get("seller_id") is not None else None,
        "seller_name": item.get("seller_name"),
        "title": item["title"],
        "listing_url": item["listing_url"],
        "price_krw": int(item["price_krw"]),
        "state": state,
        "listed_at": None,
        # 판매완료는 판매 시각을 따로 주지 않아 마지막 수정(등록) 시각으로 근사한다.
        "updated_at": updated_at if state == "active" else None,
        "sold_at": updated_at if state == "sold" else None,
        "is_comparable": True,
        "exclusion_reason": None,
        "raw": {"source_fetched_at": fetched_at, "source_item": item},
    }


def safety_v2(item: dict, listing_url: str, fetched_at: str) -> dict:
    evidence = item.get("seller_evidence") or {}
    count = evidence.get("safe_trade_count") or {}
    verified = evidence.get("status") == "available" and count.get("status") == "available" and count.get("value") is not None
    if verified:
        raw = {"source_metrics": evidence.get("source_metrics"), "source_field": count.get("source_field")}
    elif item["marketplace"] == "bunjang":
        raw = {"reason": "번개장터 MCP는 판매 횟수만 주고 안전거래 횟수와 같다고 보장하지 않음", "source_metrics": evidence.get("source_metrics")}
    else:
        raw = {"reason": "MCP 응답에 판매자의 안전거래 횟수가 없음", "seller_error": item.get("seller_error")}
    return {
        "marketplace": item["marketplace"],
        "seller_external_id": str(item["seller_id"]),
        "checked_at": evidence.get("checked_at") or item.get("seller_checked_at") or fetched_at,
        "verification_status": "verified" if verified else "unavailable",
        "safe_trade_count": int(count["value"]) if verified else None,
        "source_url": listing_url,
        "raw": raw,
    }


def normalize_v2(raw: dict, catalog: dict) -> dict:
    products_by_model: dict[str, list[dict]] = {}
    for product in catalog["products"]:
        if product.get("active", True):
            products_by_model.setdefault(product["model"], []).append(product)
    output: dict[tuple[str, str], dict] = {}
    safety: dict[tuple[str, str], dict] = {}
    for query in raw["queries"]:
        for marketplace in ("joongna", "bunjang"):
            response = query[marketplace]["response"]
            fetched_at = response.get("page_observed_at") or raw["fetched_at"]
            for item in response.get("listings") or []:
                if item.get("status") != "on_sale":
                    continue
                title = item.get("title") or ""
                product = classify(query["model"], title, item.get("description"), int(item.get("price_krw") or 0), products_by_model)
                if not product:
                    continue
                normalized = record_v2(product, item, fetched_at)
                key = (marketplace, normalized["external_listing_id"])
                output.setdefault(key, normalized)
                if normalized["seller_external_id"]:
                    safety[(marketplace, normalized["seller_external_id"])] = safety_v2(item, normalized["listing_url"], fetched_at)
            sold_response = ((query.get("sold") or {}).get(marketplace) or {}).get("response") or {}
            for item in sold_response.get("listings") or []:
                if item.get("status") != "sold":
                    continue
                title = item.get("title") or ""
                product = classify(query["model"], title, item.get("description"), int(item.get("price_krw") or 0), products_by_model)
                if not product:
                    continue
                normalized = record_v2(product, item, sold_response.get("page_observed_at") or raw["fetched_at"], "sold")
                if normalized["sold_at"]:
                    output.setdefault((marketplace, normalized["external_listing_id"]), normalized)
    return {
        "run_id": raw["run_id"],
        "fetched_at": datetime.fromisoformat(raw["fetched_at"].replace("Z", "+00:00")).astimezone(KST).isoformat(timespec="seconds"),
        "listings": sorted(output.values(), key=lambda item: (item["brand"], item["model"], item["variant"], item["marketplace"], item["external_listing_id"])),
        "seller_safety_checks": sorted(safety.values(), key=lambda item: (item["marketplace"], item["seller_external_id"])),
        "quality_issues": [],
    }


def normalize(raw: dict, catalog: dict, descriptions: dict[tuple[str, str], str] | None = None) -> dict:
    if raw.get("schema_version") == 2:
        return normalize_v2(raw, catalog)
    normalized_fetched_at = datetime.fromisoformat(raw["fetched_at"].replace("Z", "+00:00")).astimezone(KST).isoformat(timespec="seconds")
    products_by_model: dict[str, list[dict]] = {}
    for product in catalog["products"]:
        if product.get("active", True):
            products_by_model.setdefault(product["model"], []).append(product)
    output: dict[tuple[str, str], dict] = {}
    safety: dict[tuple[str, str], dict] = {}
    quality_issues: list[dict] = []
    for query in raw["queries"]:
        available = query["joongna"].get("available_listings") or []
        sold = (query["joongna"].get("sold_price_history") or {}).get("listings") or []
        active_ids = {str(item["sequence"]) for item in available if item.get("sequence") is not None}
        sold_ids = {str(item["sequence"]) for item in sold if item.get("sequence") is not None}
        overlapping_ids = active_ids & sold_ids
        if overlapping_ids:
            quality_issues.append(
                {
                    "model": query["model"],
                    "code": "joongna_active_sold_overlap",
                    "active_count": len(active_ids),
                    "sold_count": len(sold_ids),
                    "overlap_count": len(overlapping_ids),
                    "action": "overlapping_sold_listings_excluded",
                }
            )
        datasets = [
            ("joongna", "active", available, query["joongna"].get("fetched_at")),
            (
                "joongna",
                "sold",
                [item for item in sold if str(item.get("sequence")) not in overlapping_ids],
                query["joongna"].get("fetched_at"),
            ),
            ("bunjang", "active", query["bunjang"].get("listings") or [], query["bunjang"].get("fetched_at")),
        ]
        for marketplace, state, items, source_fetched_at in datasets:
            for item in items:
                title = item.get("title") or ""
                external_id = str(item.get("product_id") if marketplace == "bunjang" else item.get("sequence"))
                description = descriptions.get((marketplace, external_id)) if descriptions else None
                product = classify(
                    query["model"], title, description or item.get("description"),
                    int(item.get("price_krw") or 0), products_by_model,
                )
                if not product:
                    continue
                normalized = record(product, marketplace, item, state, source_fetched_at or raw["fetched_at"])
                normalized["raw"]["description_checked"] = description is not None
                key = (marketplace, normalized["external_listing_id"])
                if key not in output:
                    output[key] = normalized
                seller_id = normalized["seller_external_id"]
                if seller_id:
                    safety[(marketplace, seller_id)] = {
                        "marketplace": marketplace,
                        "seller_external_id": seller_id,
                        "checked_at": source_fetched_at or raw["fetched_at"],
                        "verification_status": "unavailable",
                        "safe_trade_count": None,
                        "source_url": normalized["listing_url"],
                        "raw": {"reason": "MCP 응답에 판매자의 안전거래 횟수가 없음"},
                    }
    return {
        "run_id": raw["run_id"],
        "fetched_at": normalized_fetched_at,
        "listings": sorted(output.values(), key=lambda item: (item["brand"], item["model"], item["variant"], item["marketplace"], item["external_listing_id"])),
        "seller_safety_checks": sorted(safety.values(), key=lambda item: (item["marketplace"], item["seller_external_id"])),
        "quality_issues": quality_issues,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="MCP 원본을 55fries 매물 스키마로 정규화")
    parser.add_argument("raw", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    payload = normalize(json.loads(args.raw.read_text()), json.loads(CATALOG.read_text()))
    try:
        salt = seller_privacy.load_salt()
    except seller_privacy.SaltMissing:
        # 고정 솔트가 없어도 한 번의 수집 안에서는 같은 판매자를 묶되 원문은 저장하지 않는다.
        salt = secrets.token_bytes(32)
    seller_privacy.scrub_payload(payload, salt)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print(f"normalized listings: {len(payload['listings'])}")
    print(f"seller safety checks: {len(payload['seller_safety_checks'])}")


if __name__ == "__main__":
    main()
