-- grain: one row per city per hour

select 
	readings.reading_id,
	locations.location_key,
	readings.reading_date,
	readings.reading_at_utc,
	readings.temperature_c,
	readings.humidity_pct,
	readings.precipitation_mm,
	readings.wind_speed_kmh,
	readings.is_rainy_hour,
	readings.temperature_band
from {{ ref('int_weather__readings_enriched') }} as readings
inner join {{ ref('dim_locations') }} as locations
	on readings.city = locations.city

