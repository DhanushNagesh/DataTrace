{#
  Early-career track from title keywords: 'intern', 'co_op', 'new_grad', or null. Kept apart from
  seniority because seniority's 'entry' also takes "Associate" and "Engineer I", which are not new
  grad roles, and because co-ops run on a different calendar from summer internships.

  Titles about running early-career hiring ("Intern Program Manager", "University Recruiter",
  "Early Career Recruiting Lead") are not early-career roles, so the first branch drops them.
  "Recruiting Intern" is still an intern: the exclusion only fires when the early-career word
  modifies recruit/program/talent.

  "Graduate" counts only as the leading word before a role ("Graduate Software Engineer") or after
  a year ("2026 Graduate"), since it also means graduate degree ("Graduate Research Assistant").
  Cases live in seeds/early_career_cases.csv.
#}
{% macro early_career(title) -%}
    case
        when {{ title }} ~* '\y(intern(ship)?s?|university|campus|college|early (career|talent)|new grad(uate)?)\s+(recruit|program|talent|sourc)'
            then null
        when {{ title }} ~* '\yco-?op\y'
            then 'co_op'
        when {{ title }} ~* '\yintern(s|ships?)?\y|apprentice'
            then 'intern'
        when {{ title }} ~* '\ynew grad(uate)?s?\y|\y(university|college|recent|upcoming|20[0-9]{2}) grad(uate)?s?\y|early career|\yclass of 20[0-9]{2}\y'
            or {{ title }} ~* '^graduate (software|hardware|machine|quant|data|product|engineer|analyst|ml|ai)'
            then 'new_grad'
    end
{%- endmacro %}

{# Display label for an early_career value; null stays null so filters can treat it as "not early career". #}
{% macro early_career_label(expr) -%}
    case {{ expr }}
        when 'intern' then 'Intern'
        when 'co_op' then 'Co-op'
        when 'new_grad' then 'New Grad'
    end
{%- endmacro %}
