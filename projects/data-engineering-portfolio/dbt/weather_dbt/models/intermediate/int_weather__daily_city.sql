-- grain: one row per city per day

select 
	city,
	reading_date,
	count(*) as readings_count,
	count(temperature_c) as temperature_readings_count,
	min(temperature_c) as min_temp_c,
	max(temperature_c) as max_temp_c,
	avg(temperature_c) as avg_temp_c,
	avg(humidity_pct) as avg_humidity_pct,
	sum(precipitation_mm) as total_precipitation_mm,
	sum(is_rainy_hour) as rainy_hours,
	max(wind_speed_kmh) as max_wind_speed_kmh
from {{ ref('int_weather__readings_enriched') }}
group by city, reading_date


