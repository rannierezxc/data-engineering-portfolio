-- scd type2: every version of every location, built from the dbt snapshot.

select
	{{ dbt_utils.generate_surrogate_key(['city', 'dbt_valid_from']) }} as location_version_key,
	city,
	country,
	region,
	latitude,
	longitude,
	timezone,
	climate_zone,
	dbt_valid_from as valid_from,
	dbt_valid_to as valid_to,
	dbt_valid_to is null as is_current
from {{ ref('snap_cities') }}


