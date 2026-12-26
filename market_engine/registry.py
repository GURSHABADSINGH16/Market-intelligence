"""Seed commodity registry. Extend this without changing the database design."""

COMMODITIES = [
    # Raw crops / oilseeds
    ("mustard_seed", "Mustard seed", "oilseeds", "oilseed", "quintal", 1, "Rapeseed and mustard seed"),
    ("cottonseed", "Cottonseed (Binola seed)", "oilseeds", "oilseed", "quintal", 1, "Cottonseed used for oil extraction and cake"),
    ("soybean", "Soybean", "oilseeds", "oilseed", "quintal", 1, "Soybean seed"),
    ("groundnut", "Groundnut", "oilseeds", "oilseed", "quintal", 1, "Groundnut pods or kernels; record the traded form in variety/grade"),
    ("sunflower_seed", "Sunflower seed", "oilseeds", "oilseed", "quintal", 1, "Sunflower seed"),
    ("maize", "Maize", "cereals", "grain", "quintal", 1, "Maize grain"),
    ("wheat", "Wheat", "cereals", "grain", "quintal", 1, "Wheat grain"),
    ("barley", "Barley", "cereals", "grain", "quintal", 1, "Barley grain"),
    # Processed commodities and by-products
    ("mustard_oil", "Mustard oil", "edible_oils", "oil", "quintal", 0, "Oil extracted from mustard seed"),
    ("mustard_cake", "Mustard khal", "oilseed_meals", "meal_cake", "quintal", 0, "Mustard extraction meal/cake; quality/brand must be recorded"),
    ("cottonseed_oil", "Cottonseed oil", "edible_oils", "oil", "quintal", 0, "Oil extracted from cottonseed"),
    ("cottonseed_cake", "Binola khal / cottonseed cake", "oilseed_meals", "meal_cake", "quintal", 0, "Cottonseed meal/cake"),
    ("soybean_oil", "Soybean oil", "edible_oils", "oil", "quintal", 0, "Oil extracted from soybean"),
    ("soybean_meal", "Soybean meal", "oilseed_meals", "meal_cake", "quintal", 0, "Soybean extraction meal"),
    ("groundnut_oil", "Groundnut oil", "edible_oils", "oil", "quintal", 0, "Oil extracted from groundnut"),
    ("groundnut_cake", "Groundnut cake", "oilseed_meals", "meal_cake", "quintal", 0, "Groundnut extraction cake"),
    ("sunflower_oil", "Sunflower oil", "edible_oils", "oil", "quintal", 0, "Oil extracted from sunflower seed"),
    ("sunflower_meal", "Sunflower meal", "oilseed_meals", "meal_cake", "quintal", 0, "Sunflower extraction meal"),
    ("wheat_bran", "Wheat bran (Choker)", "milling_byproducts", "milling_byproduct", "quintal", 0, "Wheat milling by-product; distinguish fine/coarse grades"),
    ("maize_feed", "Maize feed", "feed_ingredients", "other", "quintal", 0, "Maize-based feed ingredient; define exact local grade"),
    ("compound_cattle_feed", "Compound cattle feed", "finished_feed", "compound_feed", "quintal", 0, "Finished feed product; brand/formula specific"),
    ("sarson_khal", "Sarson khal", "oilseed_meals", "meal_cake", "quintal", 0, "Locally traded rapeseed/mustard cake name; avoid double-counting with mustard khal unless distinct"),
]

ALIASES = {
    "mustard_seed": ["rapeseed", "mustard", "rai", "sarson seed"],
    "cottonseed": ["binola seed", "cotton seed"],
    "mustard_cake": ["mustard khal"],
    "cottonseed_cake": ["binola khal", "cottonseed cake", "cotton seed cake"],
    "wheat_bran": ["choker", "wheat bran"],
    "sarson_khal": ["sarsom khal", "sarson cake"],
}

RELATIONSHIPS = [
    ("mustard_seed", "mustard_oil", "crushed_into", None, "variable", "Oil recovery depends on seed quality and processing."),
    ("mustard_seed", "mustard_cake", "crushed_into", None, "variable", "Meal/cake output depends on oil recovery and processing."),
    ("cottonseed", "cottonseed_oil", "crushed_into", None, "variable", "Oil recovery depends on seed quality and processing."),
    ("cottonseed", "cottonseed_cake", "crushed_into", None, "variable", "Cake output and protein depend on processing and dehulling."),
    ("soybean", "soybean_oil", "crushed_into", None, "variable", "Oil recovery depends on processing."),
    ("soybean", "soybean_meal", "crushed_into", None, "variable", "Meal output and protein depend on processing."),
    ("groundnut", "groundnut_oil", "crushed_into", None, "variable", "Depends on whether prices refer to pods or kernels."),
    ("groundnut", "groundnut_cake", "crushed_into", None, "variable", "Meal output depends on processing."),
    ("sunflower_seed", "sunflower_oil", "crushed_into", None, "variable", "Oil recovery depends on seed quality."),
    ("sunflower_seed", "sunflower_meal", "crushed_into", None, "variable", "Meal output depends on processing."),
    ("wheat", "wheat_bran", "milled_into_byproduct", None, "variable", "Bran output depends on milling extraction rate and wheat quality."),
    ("maize", "maize_feed", "processed_into", None, "variable", "Product definition must be confirmed against the shop's traded grade."),
]

SOURCE_SEEDS = [
    ("imd_api", "India Meteorological Department APIs", "IMD / Ministry of Earth Sciences", "api", "https://api.imd.gov.in/public/api_reference.html", "primary", "registration_required", "Official weather observations, forecasts, rainfall and agromet advisories; access and IP-whitelisting may apply."),
    ("nasa_power", "NASA POWER Daily API", "NASA Langley Research Center", "api", "https://power.larc.nasa.gov/docs/services/api/temporal/daily/", "primary", "available", "Historical and near-real-time gridded meteorological data; not a substitute for district rain gauges."),
    ("agmarknet", "AGMARKNET / DMI daily mandi prices", "Directorate of Marketing and Inspection", "csv", "https://data.gov.in/resource/variety-wise-daily-market-prices-data-commodity", "primary", "manual_download", "Official daily mandi prices. The listed data.gov.in API resource may not be provisioned; CSV download/import is supported."),
    ("des_apy", "Directorate of Economics and Statistics APY", "Department of Agriculture and Farmers Welfare", "csv", "https://desagri.gov.in/", "primary", "manual_download", "Historical area, production and yield; import official tables/CSVs."),
    ("upag", "Unified Portal for Agricultural Statistics (UPAg)", "Department of Agriculture and Farmers Welfare", "api", "https://upag.gov.in/", "primary", "registration_required", "Use authenticated and permitted endpoints only; connector not enabled until credentials/access are supplied."),
    ("sea", "Solvent Extractors' Association of India", "SEA", "website", "https://seaofindia.com/", "industry", "manual_download", "Industry crop estimates, oilseed processing and trade commentary."),
    ("shop_quotes", "CattleFlow supplier quotations", "CattleFlow user-entered", "manual", None, "primary", "available", "Local supplier quotes, grade, payment terms and delivery basis; kept separate from official mandi observations."),
]
