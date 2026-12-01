# Darts decision table

| Test case | x | y | Distance | Expected score |
|---|---:|---:|---:|---:|
| missed_target | -9 | 9 | 12.727922 | 0 |
| on_the_outer_circle | 0 | 10 | 10.000000 | 1 |
| on_the_middle_circle | -5 | 0 | 5.000000 | 5 |
| on_the_inner_circle | 0 | -1 | 1.000000 | 10 |
| exactly_on_centre | 0 | 0 | 0.000000 | 10 |
| near_the_centre | -0.1 | -0.1 | 0.141421 | 10 |
| just_within_the_inner_circle | 0.7 | 0.7 | 0.989949 | 10 |
| just_outside_the_inner_circle | 0.8 | -0.8 | 1.131371 | 5 |
| just_within_the_middle_circle | -3.5 | 3.5 | 4.949747 | 5 |
| just_outside_the_middle_circle | -3.6 | -3.6 | 5.091169 | 1 |
| just_within_the_outer_circle | -7.0 | 7.0 | 9.899495 | 1 |
| just_outside_the_outer_circle | 7.1 | -7.1 | 10.040916 | 0 |
| asymmetric_position_between_the_inner_and_middle_circles | 0.5 | -4 | 4.031129 | 5 |

## Specification

| Distance from centre | Required score |
|---|---:|
| 0 to 1, inclusive | 10 |
| Greater than 1 to 5, inclusive | 5 |
| Greater than 5 to 10, inclusive | 1 |
| Greater than 10 | 0 |

The three named boundary cases follow directly from the
inclusive outer limits of each scoring region.

## Unspecified behaviour

The exercise contract describes real Cartesian coordinates.
It does not specify additional behaviour for inputs outside
that contract, such as NaN or infinity. This checker imposes
no additional exception, coercion, or ordering requirements.
