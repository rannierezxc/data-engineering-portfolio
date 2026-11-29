-- singular test: air temperature on earth has never been outside about -90 to 57C.
-- Any row returned here is a data error, and the test FAILS.

select 
	reading_id,
	reading_at_utc,
	temperature_c
from {{ ref('fct_hourly_weather') }}
where temperature_c < -90 or temperature_c > 60
