-- current version of each location (scd type1. Full history lives in dim_locations_histry.

select 
	{{ dbt_utils.generate_surrogate_key(['city']) }} as location_key,
	city,
	country,
	region,
	latitude,
	longitude,
	timezone,
	climate_zone
from {{ ref('stg_seeds__cities') }}

