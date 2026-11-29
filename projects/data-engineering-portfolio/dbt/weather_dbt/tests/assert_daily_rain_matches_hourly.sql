-- singular test (reconciliation): daily rain totals must equal the sum of the hourly train
-- if the two marts disagree by more than 0.05mm, something went wrong between them

with hourly as (
	select
		location_key,
		reading_date,
		sum(precipitation_mm) as hourly_total
	from {{ ref('fct_hourly_weather') }}
	group by location_key, reading_date
)

select
	daily.city,
	daily.reading_date,
	daily.total_precipitation_mm,
	hourly.hourly_total
from {{ ref('fct_daily_weather') }} as daily
inner join hourly
	on daily.location_key = hourly.location_key
	and daily.reading_date = hourly.reading_date
where abs(coalesce(daily.total_precipitation_mm, 0) - coalesce(hourly.hourly_total, 0)) > 0.05

