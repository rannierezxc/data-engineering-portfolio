with source as (
	select * from {{ source('raw', 'weather_readings') }}
),

ranked as (
	-- safety net: if the same city-hour ever arrives twice, keep the latest copy.
	select *, 
		row_number() over (
		partition by city, 
		reading_time 
		order by ingested_at desc
		) as row_num
	from source
),

renamed as (
	select 
		{{ dbt_utils.generate_surrogate_key(['city', 'reading_time']) }} as reading_id,
		city,
		reading_time as reading_at_utc,
		reading_date,
		temperature_c,
		humidity_pct,
		precipitation_mm,
		wind_speed_kmh,
		ingested_at,
	from ranked
	where row_num = 1
)

select * from renamed
