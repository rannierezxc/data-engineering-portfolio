{% test non_negative(model, column_name) %}

--A custom generic test; it fails if this query returns any rows
select {{ column_name }}
from {{ model }}
where {{ column_name }} < 0

{% endtest %}

