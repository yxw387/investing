"""Damodaran bottom-up betas. January 2026 industry averages."""
import json
from pathlib import Path

DATA = json.loads((Path(__file__).resolve().parent / "damodaran_betas.json").read_text())
FINANCIAL = {
    "Bank (Money Center)",
    "Banks (Regional)",
    "Brokerage & Investment Banking",
    "Financial Svcs. (Non-bank & Insur",
    "Financial Svcs. (Non-bank & Insurance)",
    "Insurance (General)",
    "Insurance (Life)",
    "Insurance (Prop/Cas.)",
    "Investments & Asset Management",
    "Reinsurance",
}
INDUSTRY = {
    "Advertising Agencies": "Advertising",
    "Advertising/Marketing Services": "Advertising",
    "Aerospace & Defense": "Aerospace/Defense",
    "Airlines": "Air Transport",
    "Apparel Manufacturing": "Apparel",
    "Apparel Retail": "Retail (Special Lines)",
    "Apparel/Footwear": "Apparel",
    "Footwear & Accessories": "Shoe",
    "Luxury Goods": "Apparel",
    "Auto Manufacturers": "Auto & Truck",
    "Motor Vehicles": "Auto & Truck",
    "Auto Parts": "Auto Parts",
    "Auto Parts: OEM": "Auto Parts",
    "Auto & Truck Dealerships": "Retail (Automotive)",
    "Rubber& Tires": "Rubber& Tires",
    "Major Banks": "Bank (Money Center)",
    "Banks - Diversified": "Bank (Money Center)",
    "Regional Banks": "Banks (Regional)",
    "Banks - Regional": "Banks (Regional)",
    "Beverages: Alcoholic": "Beverage (Alcoholic)",
    "Beverages - Brewers": "Beverage (Alcoholic)",
    "Beverages - Wineries & Distilleries": "Beverage (Alcoholic)",
    "Beverages: Non-Alcoholic": "Beverage (Soft)",
    "Beverages - Non-Alcoholic": "Beverage (Soft)",
    "Broadcasting": "Broadcasting",
    "Investment Banks/Brokers": "Brokerage & Investment Banking",
    "Capital Markets": "Brokerage & Investment Banking",
    "Financial Data & Stock Exchanges": "Brokerage & Investment Banking",
    "Building Materials": "Building Materials",
    "Construction Materials": "Building Materials",
    "Building Products": "Construction Supplies",
    "Building Products & Equipment": "Construction Supplies",
    "Specialty Business Services": "Business & Consumer Services",
    "Consulting Services": "Business & Consumer Services",
    "Security & Protection Services": "Business & Consumer Services",
    "Rental & Leasing Services": "Business & Consumer Services",
    "Personal Services": "Business & Consumer Services",
    "Miscellaneous Commercial Services": "Business & Consumer Services",
    "Staffing & Outsourcing Services": "Business & Consumer Services",
    "Telecom Services": "Telecom. Services",
    "Specialty Telecommunications": "Telecom. Services",
    "Major Telecommunications": "Telecom. Services",
    "Wireless Telecommunications": "Telecom (Wireless)",
    "Chemicals": "Chemical (Diversified)",
    "Chemicals: Major Diversified": "Chemical (Diversified)",
    "Specialty Chemicals": "Chemical (Specialty)",
    "Chemicals: Specialty": "Chemical (Specialty)",
    "Agricultural Inputs": "Chemical (Basic)",
    "Chemicals: Agricultural": "Chemical (Basic)",
    "Coal": "Coal & Related Energy",
    "Information Technology Services": "Computer Services",
    "Data Processing Services": "Computer Services",
    "Computer Hardware": "Computers/Peripherals",
    "Computer Processing Hardware": "Computers/Peripherals",
    "Computer Peripherals": "Computers/Peripherals",
    "Consumer Electronics": "Electronics (Consumer & Office)",
    "Electronic Components": "Electronics (General)",
    "Electronics/Appliances": "Electronics (Consumer & Office)",
    "Electronic Equipment/Instruments": "Electronics (General)",
    "Scientific & Technical Instruments": "Electronics (General)",
    "Engineering & Construction": "Engineering/Construction",
    "Entertainment": "Entertainment",
    "Movies/Entertainment": "Entertainment",
    "Electronic Gaming & Multimedia": "Software (Entertainment)",
    "Waste Management": "Environmental & Waste Services",
    "Pollution & Treatment Controls": "Environmental & Waste Services",
    "Farm Products": "Farming/Agriculture",
    "Agricultural Commodities/Milling": "Farming/Agriculture",
    "Credit Services": "Financial Svcs. (Non-bank & Insurance)",
    "Mortgage Finance": "Financial Svcs. (Non-bank & Insurance)",
    "Financial Conglomerates": "Financial Svcs. (Non-bank & Insurance)",
    "Insurance Brokers": "Financial Svcs. (Non-bank & Insurance)",
    "Packaged Foods": "Food Processing",
    "Food: Major Diversified": "Food Processing",
    "Food: Meat/Fish/Dairy": "Food Processing",
    "Food: Specialty/Candy": "Food Processing",
    "Confectioners": "Food Processing",
    "Food Distribution": "Food Wholesalers",
    "Home Furnishings": "Furn/Home Furnishings",
    "Furnishings, Fixtures & Appliances": "Furn/Home Furnishings",
    "Solar": "Green & Renewable Energy",
    "Alternative Power Generation": "Green & Renewable Energy",
    "Medical Devices": "Healthcare Products",
    "Medical Instruments & Supplies": "Healthcare Products",
    "Medical Specialties": "Healthcare Products",
    "Diagnostics & Research": "Healthcare Products",
    "Medical Distribution": "Healthcare Support Services",
    "Medical Distributors": "Healthcare Support Services",
    "Healthcare Plans": "Healthcare Support Services",
    "Health Information Services": "Heathcare Information and Technology",
    "Residential Construction": "Homebuilding",
    "Medical Care Facilities": "Hospitals/Healthcare Facilities",
    "Medical/Nursing Services": "Hospitals/Healthcare Facilities",
    "Resorts & Casinos": "Hotel/Gaming",
    "Casinos/Gaming": "Hotel/Gaming",
    "Lodging": "Hotel/Gaming",
    "Travel Services": "Hotel/Gaming",
    "Leisure": "Recreation",
    "Household & Personal Products": "Household Products",
    "Household/Personal Care": "Household Products",
    "Internet Content & Information": "Software (Internet)",
    "Internet Software/Services": "Software (Internet)",
    "Internet Retail": "Retail (Special Lines)",
    "Insurance - Diversified": "Insurance (General)",
    "Multi-Line Insurance": "Insurance (General)",
    "Insurance - Life": "Insurance (Life)",
    "Insurance - Property & Casualty": "Insurance (Prop/Cas.)",
    "Insurance - Reinsurance": "Reinsurance",
    "Asset Management": "Investments & Asset Management",
    "Investment Managers": "Investments & Asset Management",
    "Specialty Industrial Machinery": "Machinery",
    "Industrial Machinery": "Machinery",
    "Farm & Heavy Construction Machinery": "Machinery",
    "Trucks/Construction/Farm Machinery": "Machinery",
    "Tools & Accessories": "Machinery",
    "Tools & Hardware": "Machinery",
    "Metal Fabrication": "Machinery",
    "Industrial Specialties": "Machinery",
    "Miscellaneous Manufacturing": "Machinery",
    "Electrical Products": "Electrical Equipment",
    "Electrical Equipment & Parts": "Electrical Equipment",
    "Other Metals/Minerals": "Metals & Mining",
    "Aluminum": "Metals & Mining",
    "Copper": "Metals & Mining",
    "Gold": "Metals & Mining",
    "Precious Metals": "Precious Metals",
    "Steel": "Steel",
    "Integrated Oil": "Oil/Gas (Integrated)",
    "Oil & Gas Integrated": "Oil/Gas (Integrated)",
    "Oil & Gas E&P": "Oil/Gas (Production and Exploration)",
    "Oil & Gas Production": "Oil/Gas (Production and Exploration)",
    "Oil & Gas Midstream": "Oil/Gas Distribution",
    "Oil & Gas Refining & Marketing": "Oil/Gas Distribution",
    "Oil & Gas Equipment & Services": "Oilfield Svcs/Equip.",
    "Oilfield Services/Equipment": "Oilfield Svcs/Equip.",
    "Packaging & Containers": "Packaging & Container",
    "Paper/Forest Products": "Paper/Forest Products",
    "Utilities - Regulated Electric": "Power",
    "Electric Utilities": "Power",
    "Utilities - Independent Power Producers": "Power",
    "Utilities - Diversified": "Utility (General)",
    "Utilities - Regulated Gas": "Utility (General)",
    "Gas Distributors": "Utility (General)",
    "Utilities - Regulated Water": "Utility (Water)",
    "Publishing": "Publishing & Newspapers",
    "REIT - Specialty": "R.E.I.T.",
    "REIT - Residential": "R.E.I.T.",
    "REIT - Healthcare Facilities": "R.E.I.T.",
    "REIT - Industrial": "R.E.I.T.",
    "REIT - Office": "R.E.I.T.",
    "REIT - Diversified": "R.E.I.T.",
    "REIT - Hotel & Motel": "R.E.I.T.",
    "Real Estate Investment Trusts": "R.E.I.T.",
    "REIT - Retail": "Retail (REITs)",
    "Real Estate Development": "Real Estate (Development)",
    "Real Estate Services": "Real Estate (Operations & Services)",
    "Restaurants": "Restaurant/Dining",
    "Discount Stores": "Retail (General)",
    "Grocery Stores": "Retail (Grocery and Food)",
    "Drugstore Chains": "Retail (Grocery and Food)",
    "Specialty Retail": "Retail (Special Lines)",
    "Specialty Stores": "Retail (Special Lines)",
    "Home Improvement Retail": "Retail (Building Supply)",
    "Wholesale Distributors": "Retail (Distributors)",
    "Industrial Distribution": "Retail (Distributors)",
    "Semiconductors": "Semiconductor",
    "Semiconductor Equipment & Materials": "Semiconductor Equip",
    "Electronic Production Equipment": "Semiconductor Equip",
    "Marine Shipping": "Shipbuilding & Marine",
    "Software - Application": "Software (System & Application)",
    "Packaged Software": "Software (System & Application)",
    "Software - Infrastructure": "Software (System & Application)",
    "Communication Equipment": "Telecom. Equipment",
    "Telecommunications Equipment": "Telecom. Equipment",
    "Tobacco": "Tobacco",
    "Air Freight/Couriers": "Transportation",
    "Integrated Freight & Logistics": "Transportation",
    "Other Transportation": "Transportation",
    "Railroads": "Transportation (Railroads)",
    "Trucking": "Trucking",
    "Conglomerates": "Diversified",
    "Pharmaceuticals: Major": "Drugs (Pharmaceutical)",
    "Pharmaceuticals: Other": "Drugs (Pharmaceutical)",
    "Drug Manufacturers - General": "Drugs (Pharmaceutical)",
    "Drug Manufacturers - Specialty & Generic": "Drugs (Pharmaceutical)",
    "Biotechnology": "Drugs (Biotechnology)",
    "Other Consumer Specialties": "Household Products",
    "Other Consumer Services": "Business & Consumer Services",
    "Textiles": "Apparel",
}
SECTOR = {
    "Financials": "Total Market",
    "Financial Services": "Total Market",
    "Finance": "Total Market",
    "Real Estate": "Real Estate (General/Diversified)",
    "Utilities": "Power",
    "Energy": "Oil/Gas (Production and Exploration)",
    "Energy Minerals": "Oil/Gas (Production and Exploration)",
    "Health Technology": "Drugs (Pharmaceutical)",
    "Health Care": "Healthcare Products",
    "Health Services": "Healthcare Support Services",
    "Technology Services": "Software (System & Application)",
    "Information Technology": "Software (System & Application)",
    "Electronic Technology": "Electronics (General)",
    "Communications": "Telecom. Services",
    "Communication Services": "Entertainment",
    "Consumer Staples": "Food Processing",
    "Consumer Non-Durables": "Food Processing",
    "Consumer Discretionary": "Retail (Special Lines)",
    "Consumer Durables": "Furn/Home Furnishings",
    "Consumer Services": "Restaurant/Dining",
    "Retail Trade": "Retail (General)",
    "Industrials": "Machinery",
    "Producer Manufacturing": "Machinery",
    "Industrial Services": "Oilfield Svcs/Equip.",
    "Transportation": "Transportation",
    "Materials": "Chemical (Specialty)",
    "Process Industries": "Chemical (Specialty)",
    "Non-Energy Minerals": "Metals & Mining",
    "Distribution Services": "Retail (Distributors)",
    "Commercial Services": "Business & Consumer Services",
}


def region(market):
    return "US" if market == "US" else "CN"


def lookup(market, industry, sector):
    table = DATA[region(market)]
    name = INDUSTRY.get(industry or "") or SECTOR.get(sector or "") or (
        "Total Market" if (sector or "") in ("Financials", "Financial Services", "Finance") else "Total Market (without financials)"
        if region(market) == "US"
        else "Total Market (without financials)"
    )
    row = table.get(name) or table.get("Total Market (without financials)") or table["Total Market"]
    missing = row.get("unlevered") is None or row.get("levered") is None
    if missing:
        if name in ("R.E.I.T.", "Retail (REITs)"):
            fallback = "Real Estate (General/Diversified)"
        elif name == "Food Wholesalers":
            fallback = "Food Processing"
        elif name in FINANCIAL or (sector or "") in ("Financials", "Financial Services", "Finance"):
            fallback = "Total Market"
        else:
            fallback = "Total Market (without financials)"
        row = table.get(fallback) or table["Total Market"]
        if row.get("unlevered") is None or row.get("levered") is None:
            fallback = "Total Market"
            row = table["Total Market"]
        name = fallback
    return name, row


def financial(sector, industry_name):
    return (sector or "") in ("Financials", "Financial Services", "Finance") or industry_name in FINANCIAL


def levered_beta(market, industry, sector, debt=None, equity=None, tax=0.21, debt_equity=None):
    name, row = lookup(market, industry, sector)
    if financial(sector, name):
        return row["levered"], name, "金融业直接用行业杠杆 β"
    de = None
    if debt is not None and equity and equity > 0:
        de = max(debt, 0) / equity
    elif debt_equity is not None and debt_equity >= 0:
        de = debt_equity
    if de is None:
        return row["levered"], name, "资本结构缺失，用行业杠杆 β"
    beta = row["unlevered"] * (1 + (1 - tax) * de)
    return beta, name, f"行业去杠杆 β {row['unlevered']:.2f} 按 D/E {de:.2f} 再杠杆"


def apply(row, capital):
    tax = capital.get("tax")
    if tax is None:
        tax = 0.21 if row.get("market") == "US" else 0.165 if row.get("market") == "HK" else 0.25
    beta, industry, note = levered_beta(
        row.get("market"),
        row.get("industry"),
        row.get("sector"),
        capital.get("debt"),
        capital.get("cap"),
        tax,
        _num(row.get("debt_equity")),
    )
    if capital.get("beta_reg") is None:
        capital["beta_reg"] = capital.get("beta")
    capital["beta"] = beta
    capital["beta_industry"] = industry
    capital["beta_source"] = DATA["us_url"] if row.get("market") == "US" else DATA["cn_url"]
    rf, erp = capital.get("rf"), capital.get("erp")
    if rf is None or erp is None:
        return capital
    capital["ke"] = rf + beta * erp
    notes = [
        x
        for x in (capital.get("basis") or "").split("，")
        if x
        and "回归 β" not in x
        and "β 用市场代理" not in x
        and "β 为负" not in x
        and "Damodaran 2026-01" not in x
        and "行业样本" not in x
        and "bottom-up β" not in x
        and "行业去杠杆 β" not in x
        and "金融业直接用" not in x
        and "资本结构缺失" not in x
        and "β 波动较大" not in x
        and "资本成本较低" not in x
        and "需复核永续增长率" not in x
    ]
    notes.insert(0, f"Damodaran 2026-01 {industry} bottom-up β，{note}")
    sample = (DATA[region(row.get("market"))].get(industry) or {}).get("firms")
    if isinstance(sample, (int, float)) and sample < 5:
        notes.append(f"行业样本 {int(sample)} 家，β 波动较大")
    if capital.get("beta_reg") is not None:
        notes.append(f"两年回归 β {capital['beta_reg']:.2f} 仅作对照")
    financial_firm = financial(row.get("sector"), industry)
    if not financial_firm and capital.get("wd") is not None and capital.get("kd") is not None:
        wd = capital["wd"]
        capital["wacc"] = capital["ke"] * (1 - wd) + wd * capital["kd"] * (1 - tax)
        if capital["wacc"] <= 0.03:
            notes.append("资本成本较低，需复核永续增长率与折现率间距")
        if capital.get("roic_used") is not None:
            capital["spread"] = capital["roic_used"] - capital["wacc"]
    capital["basis"] = "，".join(notes)
    return capital


def _num(value):
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number
