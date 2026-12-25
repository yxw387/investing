"""Qualitative earnings exposure to demand, credit, commodity and capex cycles.

These analyst assumptions are independent of share-price volatility and of
the current stage of any cycle. Low exposure may still mean high event risk.
Background: https://clearingcustody.fidelity.com/insights/spotlights/sector-investing
"""
from html import unescape

_INDUSTRY = {}
_ISSUER = {}

def _norm(value):
    return ' '.join(unescape(str(value or '')).casefold().split())

def _group(level, reason, industries):
    for label in industries.split('|'):
        key = _norm(label)
        if key in _INDUSTRY:
            raise ValueError(label)
        _INDUSTRY[key] = (level, reason)

def _names(level, reason, symbols):
    for symbol in symbols.split():
        if symbol in _ISSUER:
            raise ValueError(symbol)
        _ISSUER[symbol] = (level, reason)

_group('high','商品价格、库存与新增产能共同影响利润。','Agricultural Inputs|Chemicals|Copper|Gold|Steel|Farm Products')
_group('high','油气价格和勘探预算影响收入及设备利用率。','Oil & Gas E&P|Oil & Gas Equipment & Services|Oil & Gas Integrated')
_group('high','炼油利润取决于成品油与原油的价差。','Oil & Gas Refining & Marketing')
_group('high','资本开支、库存和产能利用率共同放大盈利波动。','Semiconductor Equipment & Materials|Semiconductors|Computer Hardware|Solar|Electronic Components')
_group('high','大额订单随设备更新和企业资本开支变化。','Farm & Heavy Construction Machinery|Rental & Leasing Services|Electrical Equipment & Parts')
_group('high','按揭成本、开工及房屋成交影响订单。','Building Materials|Residential Construction|Mortgage Finance|Home Improvement Retail|Furnishings, Fixtures & Appliances|Real Estate Services')
_group('high','大件消费可推迟，需求对信贷条件敏感。','Auto & Truck Dealerships|Auto Manufacturers|Auto Parts')
_group('high','旅客预算变化与固定成本放大盈利波动。','Airlines|Lodging|Travel Services|Resorts & Casinos|REIT - Hotel & Motel')
_group('high','货量与运价同时影响运输利润。','Integrated Freight & Logistics|Trucking|Railroads')
_group('medium','可选消费和库存折扣影响利润，须区分行业波动和品牌受损。','Apparel Manufacturing|Apparel Retail|Footwear & Accessories|Luxury Goods|Specialty Retail')
_group('high','休闲大件采购和渠道库存放大波动。','Leisure')
_names('high','商用卡车更新和发动机需求随经济周期变化。','CMI')
_group('high','信贷供需、息差与坏账周期影响盈利。','Banks - Diversified|Banks - Regional|Credit Services')
_group('high','发行、交易和融资活动受市场周期影响。','Capital Markets')
_group('high','企业可迅速削减广告投放。','Advertising Agencies|Internet Content & Information')
_group('high','办公需求、空置率和再融资成本影响租金回报。','REIT - Office')
_group('high','电力批发价格和燃料成本影响发电利润。','Utilities - Independent Power Producers')

_group('medium','长期订单缓冲商业航空和设备投资波动。','Aerospace & Defense')
_group('medium','更新、维护和存量订单可缓冲项目开支波动。','Building Products & Equipment|Engineering & Construction|Industrial Distribution|Specialty Industrial Machinery|Tools & Accessories|Security & Protection Services|Conglomerates|Pollution & Treatment Controls')
_group('medium','设备更新和客户预算影响订单节奏。','Communication Equipment|Consumer Electronics|Scientific & Technical Instruments|Diagnostics & Research')
_group('medium','工业需求与原料价差影响利润，下游客户较分散。','Specialty Chemicals|Packaging & Containers')
_group('medium','运输合约可缓冲能源价格变化，仍受输量影响。','Oil & Gas Midstream')
_group('medium','日常需求提供支撑，客流与客单价仍会波动。','Food Distribution|Internet Retail|Restaurants|Discount Stores')
_group('medium','娱乐预算可压缩，产品发布节奏也影响收入。','Electronic Gaming & Multimedia|Entertainment')
_group('medium','市场估值、资金流动或发行量影响收费基数。','Asset Management|Financial Data & Stock Exchanges')
_group('medium','利率、投资收益和承保定价周期影响利润。','Insurance - Diversified|Insurance - Life|Insurance - Property & Casualty|Insurance - Reinsurance')
_group('medium','长租约缓冲短期需求变化，续租与融资成本仍有影响。','REIT - Diversified|REIT - Healthcare Facilities|REIT - Industrial|REIT - Residential|REIT - Retail|REIT - Specialty')
_group('medium','企业项目开支与用工变化影响新增业务。','Consulting Services|Information Technology Services|Specialty Business Services')
_group('medium','续费提供缓冲，客户预算影响扩容及新签合同。','Software - Application|Software - Infrastructure')
_group('medium','择期诊疗和医院设备预算可推迟。','Medical Instruments & Supplies|Medical Devices')

_group('low','日常必需消费较稳定，仍需关注成本与提价。','Beverages - Brewers|Beverages - Non-Alcoholic|Beverages - Wineries & Distilleries|Confectioners|Grocery Stores|Household & Personal Products|Packaged Foods|Tobacco')
_group('low','患者需求较稳定，主要风险为专利、审批与定价。','Drug Manufacturers - General|Drug Manufacturers - Specialty & Generic')
_group('low','宏观需求关联较弱，研发结果与融资风险可能很高。','Biotechnology')
_group('low','必要医疗需求较稳定，关注报销政策和成本变化。','Healthcare Plans|Health Information Services|Medical Care Facilities|Medical Distribution')
_group('low','基础服务持续需求和费率监管缓冲经济波动。','Utilities - Regulated Electric|Utilities - Regulated Gas|Utilities - Regulated Water|Utilities - Diversified')
_group('low','持续性服务和经常性付费缓冲需求变化。','Telecom Services|Waste Management|Personal Services|Insurance Brokers')

# Issuer exceptions take precedence over broad vendor labels.
_names('high','锂价、库存和矿山供给影响盈利。','ALB')
# https://www.sec.gov/Archives/edgar/data/1489393/000148939326000012/lyb-20251231.htm
_names('high','聚烯烃价差和行业开工率影响利润。','LYB')
_names('high','家具家居消费与房屋成交和装修需求相关。','WSM')
_names('high','木材价格及新屋开工量影响利润。','WY')
_names('high','加密资产价格与交易活跃度影响手续费。','COIN')
_names('high','数据中心建设与光通信设备投资影响订单。','COHR CIEN LITE')
_names('high','商用飞机交付和航空公司资本开支影响业绩。','BA')
_names('medium','维修替换需求通常比新车购买更难推迟。','AZO ORLY GPC')
# https://www.sec.gov/Archives/edgar/data/1403161/000140316126000079/v-20260331.htm
_names('medium','支付量和跨境消费影响收费，区别于直接放贷。','V MA PYPL FISV GPN')
_names('medium','折扣定位可部分缓冲服饰消费收缩。','TJX ROST')
_names('medium','高端美妆需求随消费预算和渠道库存变化。','EL')
_names('low','基础食品和日用品需求相对稳定。','WMT COST')
_names('low','政府长期采购缓冲商业需求波动，留意预算变化。','LMT NOC GD HII LHX AXON')
_names('low','医疗检测或长期用药需求相对稳定。','DGX LH DVA AZN')
_names('low','必要服务及长期合同降低短期需求敏感度。','VRSN JKHY TYL VRSK')

def exposure(symbol, industry):
    """Return a (level, Chinese reason) tuple. Never impute low from missing data."""
    key = str(symbol or '').strip().upper().replace('.', '-')
    return _ISSUER.get(key) or _INDUSTRY.get(_norm(industry)) or (
        'unknown','行业资料缺失或未覆盖，需人工核实主营业务。')

# TradingView's industry taxonomy differs from Finviz.
def asian_exposure(industry):
    for level,why,items in ASIA_GROUPS:
        if industry in items:return level,why
    return 'unknown','行业资料缺失或未覆盖，需人工核实主营业务。'
ASIA_GROUPS=[
('high','价格和库存对供需周期敏感。','Agricultural Commodities/Milling|Aluminum|Chemicals: Agricultural|Coal|Construction Materials|Integrated Oil|Oil & Gas Production|Oilfield Services/Equipment|Other Metals/Minerals|Precious Metals|Steel'.split('|')),
('high','订单受设备投资、库存和产能利用率影响。','Computer Peripherals|Computer Processing Hardware|Electronic Components|Electronic Production Equipment|Electrical Products|Industrial Machinery|Semiconductors|Trucks/Construction/Farm Machinery'.split('|')),
('high','大件消费、客流或货运需求波动可能放大利润变动。','Airlines|Auto Parts: OEM|Casinos/Gaming|Home Furnishings|Marine Shipping|Motor Vehicles|Railroads|Air Freight/Couriers'.split('|')),
('medium','消费预算、渠道库存或客流变化影响利润。','Apparel/Footwear|Automotive Aftermarket|Beverages: Alcoholic|Discount Stores|Electronics/Appliances|Internet Retail|Movies/Entertainment|Other Consumer Services|Other Consumer Specialties|Restaurants|Specialty Stores|Wholesale Distributors'.split('|')),
('medium','项目支出、客户预算及竞争格局影响盈利。','Advertising/Marketing Services|Aerospace & Defense|Alternative Power Generation|Chemicals: Specialty|Data Processing Services|Electronic Equipment/Instruments|Engineering & Construction|Industrial Specialties|Information Technology Services|Internet Software/Services|Miscellaneous Commercial Services|Miscellaneous Manufacturing|Other Transportation|Packaged Software|Telecommunications Equipment|Tools & Hardware'.split('|')),
('low','基本消费或经常性需求相对稳定，仍需核查政策及竞争。','Beverages: Non-Alcoholic|Electric Utilities|Food: Major Diversified|Food: Meat/Fish/Dairy|Food: Specialty/Candy|Gas Distributors|Household/Personal Care|Major Telecommunications|Specialty Telecommunications|Wireless Telecommunications'.split('|')),
('low','医疗需求与宏观周期关联较弱，研发、医保和监管风险另评。','Biotechnology|Drugstore Chains|Medical Distributors|Medical Specialties|Medical/Nursing Services|Pharmaceuticals: Major|Pharmaceuticals: Other'.split('|')),
('high','金融和房地产需独立分析信用及资产周期。','Investment Banks/Brokers|Investment Managers|Major Banks|Multi-Line Insurance|Real Estate Development|Real Estate Investment Trusts|Regional Banks'.split('|'))]
