{#
  US place names as regex alternations, shared by is_us_location and dedup_title so a city added
  for one is known to the other. Georgia is left out of the states because it is also a country.
#}
{% macro us_state_names() -%}
alabama|alaska|arizona|arkansas|california|colorado|connecticut|delaware|florida|hawaii|idaho|illinois|indiana|iowa|kansas|kentucky|louisiana|maine|maryland|massachusetts|michigan|minnesota|mississippi|missouri|montana|nebraska|nevada|new hampshire|new jersey|new mexico|new york|north carolina|north dakota|ohio|oklahoma|oregon|pennsylvania|rhode island|south carolina|south dakota|tennessee|texas|utah|vermont|virginia|washington|wisconsin|wyoming
{%- endmacro %}

{% macro us_state_codes() -%}
AL|AK|AZ|AR|CA|CO|CT|DE|DC|FL|GA|HI|ID|IL|IN|IA|KS|KY|LA|ME|MD|MA|MI|MN|MS|MO|MT|NE|NV|NH|NJ|NM|NY|NC|ND|OH|OK|OR|PA|RI|SC|SD|TN|TX|UT|VT|VA|WA|WV|WI|WY
{%- endmacro %}

{% macro us_city_names() -%}
nyc|san francisco|bay area|seattle|boston|chicago|austin|los angeles|denver|atlanta|palo alto|mountain view|san jose|san mateo|menlo park|redwood city|sunnyvale|oakland|san diego|miami|dallas|houston|philadelphia|pittsburgh|minneapolis|salt lake city|phoenix|nashville|raleigh|orlando|wichita
{%- endmacro %}
