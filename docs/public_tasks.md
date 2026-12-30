# Public tasks

[public.yaml](../realtime_tasks/sets/public.yaml) defines the suite's membership and order;
`uv run tide run --bench realtime-bench` plays it.

Realtime-Bench 1.5 has 15 tasks in three categories, five each. Work and Life tasks are web apps
(`realtime_tasks/web/`, the `realtime` adapter), each modelled on a real product under a fictional
name. Play tasks are adopted open-source desktop games, under their real names, played in the
browser through the desktop bridge (`realtime_tasks/game/`, the `desktop_game` adapter,
[its README](../realtime_tasks/game/desktop_bridge/README.md)).

[`tasks/`](../tasks/README.md) has the same 15 as task folders, for a finished product, a model by its
name, or a person.

## Work

| Task | Objective |
| --- | --- |
| `rt_cuewright_street_wash_at_the_door_a` | Fire the street-sound cue the moment the shop door opens, with the room tone kept underneath. |
| `rt_labelcrest_pickup_shift_rebook_a` | Rebook today's carrier pickup for the full window the seller confirms, before the original cutoff. |
| `rt_nightbell_origin_backup_help_a` | Page the backup on-call when the origin specialist declines, while the outage is live. |
| `rt_skyfold_reverse_taxi_a` | Switch the airport to the opposite runway when the tailwind gets too strong, keeping traffic separated. |
| `rt_rushvale_blind_playthrough_spoiler_a` | Take a shortcut spoiler down from live stream chat before the streamer looks again. |

## Life

| Task | Objective |
| --- | --- |
| `rt_campfinch_fernbar_cue_split_a` | Take over both nights of a friend's split campsite stay as each is cancelled. |
| `rt_wrenfield_two_camp_openings_a` | Enroll a child in two full-day camp weeks as each opens, and pay before it fills. |
| `rt_hushgate_night_two_vents_a` | Bypass two windows opened for air before the Night alarm's exit countdown ends. |
| `rt_hushgate_recover_workshop_exit_a` | Recover a failed Away arming by bypassing the stuck sensor, before leaving the house. |
| `rt_tickmoor_offer_break_a` | Buy 100 shares at or under a limit once the stock breaks out, leaving no buy order working. |

## Play

| Task | Objective |
| --- | --- |
| `frozen_bubble_level50` | Frozen Bubble 2.212, level 50: clear the board within 3 minutes. |
| `pingus_jungle1` | Pingus 0.7.6, "The jungle / have fun part one": save at least 30 of 50 pingus within 1:40. |
| `nibbles_level1_eat3` | GNOME Nibbles 4.2.2, level 1, alone: eat 3 apples within 2 minutes. |
| `nibbles_level10_eat2` | GNOME Nibbles 4.2.2, level 10 (a maze), alone: eat 2 apples within 2 minutes. |
| `quadrapassel_difficulty5_clear3` | Quadrapassel 51.1 at difficulty 5, partly filled board: clear 3 rows within 2 minutes. |
