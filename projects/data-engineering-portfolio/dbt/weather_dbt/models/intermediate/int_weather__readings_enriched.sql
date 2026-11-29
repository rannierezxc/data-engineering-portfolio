with readings as (
	select * from {{ ref('stg_weather__readings') }}
),

cities as (
	select * from {{ ref('stg_seeds__cities') }}
)

select 
	readings.reading_id,
	readings.city,
	cities.country,
	cities.climate_zone,
	readings.reading_at_utc,
	readings.reading_date,
	readings.temperature_c,
	readings.humidity_pct,
	readings.precipitation_mm,
	readings.wind_speed_kmh,
	case when readings.precipitation_mm >0 then 1 else 0 end as is_rainy_hour,
	case 
		when readings.temperature_c is null then 'unknown'
		when readings.temperature_c >= 32 then 'hot'
		when readings.temperature_c >= 24 then 'warm'
		when readings.temperature_c >= 15 then 'mild'
		else 'cold'
	end  as temperature_band
from readings
inner join cities
	on readings.city = cities.city

