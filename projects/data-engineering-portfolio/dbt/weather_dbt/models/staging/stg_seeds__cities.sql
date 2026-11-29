select 
	city,
	country,
	region,
	cast(latitude as {{ dbt.type_float() }}) as latitude,
	cast(longitude as {{ dbt.type_float() }}) as longitude,
	timezone,
	climate_zone
from {{ ref('cities') }}

