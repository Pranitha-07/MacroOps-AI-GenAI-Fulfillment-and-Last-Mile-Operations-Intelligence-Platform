# Business impact framework

This MVP has **not** been used by real operators. No improvement has been measured. "Baseline" values come from the synthetic data; targets and "before" process times are **assumptions** to be tested in a pilot.

## Before vs after (process)
| Activity | Before (assumed) | With MacroOps AI |
|---|---|---|
| Finding problems | Manual review of separate spreadsheets | One prioritised exception list |
| Explaining a late order | Manually matching order, picking and delivery records | Joined automatically with a suggested cause |
| Looking up a procedure | Searching documents or asking a senior | Question answered with the SOP and its source |
| Tracking actions | Chat messages and memory | Logged Open → Resolved workflow |

## Metrics
| Metric | Baseline | Source of baseline | Target (assumption) | How to measure in a pilot |
|---|---|---|---|---|
| SLA breach rate | 89.7% | Data | 5 points lower | Pilot stores vs control stores |
| Inventory accuracy | 89.4% | Data | 95% | Weekly cycle counts |
| SKU rows with variance above 10 units | 10,971 of 40,000 | Data | Halve | Weekly cycle counts |
| Picker productivity | 22.4 items per hour | Data | 10% higher | Picking system logs |
| Exception resolution time | Not in data (assume 4 hours) | Assumption | 1 hour | Time between first and last log entry, plus detection time |
| Manager investigation time | Not in data (assume 15 min per issue) | Assumption | 5 min | Time study |
| AI adoption | 0 (new tool) | Not applicable | 60% of managers weekly | Usage logging (not yet built) |

## What the data does support
- 4,545 High-severity exceptions exist across the month, so prioritisation is needed. Most are stock variances (3,232) and SLA breaches over 20 minutes late (1,232).
- Among orders with picking and delivery records, slow picking (13.5% of late vs 6.2% of on-time) and large baskets (11.5% vs 4.5%) are more common in late orders. Rider delay and distance are not. This is association, and suggests picking is the first place to experiment.
- Copilot responses took well under 1 second in rule-based mode.

## What it does not support
Any claim of money saved, breach reduction or time saved. Those need a pilot with a control group.

## Illustrative arithmetic (assumption, not a forecast)
If a manager handled 20 issues a day and each investigation fell from 15 to 5 minutes, that would free 200 minutes a day. All three inputs are assumed.
