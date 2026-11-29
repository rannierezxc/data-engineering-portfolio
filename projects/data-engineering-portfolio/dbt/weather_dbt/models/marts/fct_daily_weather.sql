-- grain: one row per city per day, with trend columns for dashboards.

with daily as (
	select * from {{ ref('int_weather__daily_city') }}
)

select 
	{{ dbt_utils.generate_surrogate_key(['daily.city', 'daily.reading_date']) }} as daily_weather_id,
	locations.location_key,
	daily.city,
	daily.reading_date,
	daily.readings_count,
	daily.min_temp_c,
	daily.max_temp_c,
	round(daily.avg_temp_c, 2) as avg_temp_c,
	daily.max_temp_c - daily.min_temp_c as temp_range_c,
	round(daily.avg_humidity_pct, 1) as avg_humidity_pct,
	round(daily.total_precipitation_mm, 2) as total_precipitation_mm,
	daily.rainy_hours,
	daily.max_wind_speed_kmh,
	round(
		avg(daily.avg_temp_c) over (
			partition by daily.city
			order by daily.reading_date
			rows between 6 preceding and current row
		), 2
	) as avg_temp_c_7d,
	round(
		daily.avg_temp_c - lag(daily.avg_temp_c) over (
			partition by daily.city
			order by daily.reading_date
		), 2
	) as avg_temp_change_vs_prev_day
from daily
inner join {{ ref('dim_locations') }} as locations
	on daily.city = locations.city

