"""Exercise name -> (primary muscle, secondary muscles), for workouts that arrive without Hevy's own
muscle tags (i.e. via Strava). Ordered keyword rules; the first match wins. Names use the body-map ids."""
import re

# (pattern, primary, secondary). Patterns are matched against the lower-cased exercise name.
RULES = [
    (r"calf|calves|tibialis|fibula", "calves", []),
    (r"hip thrust|glute bridge|glute kick|frog pump", "glutes", ["hamstrings"]),
    (r"hip abduct|abductor|clamshell|lateral band walk", "abductors", ["glutes"]),
    (r"hip adduct|adductor|copenhagen", "adductors", []),
    (r"romanian|rdl|stiff leg|good morning|nordic|leg curl|hamstring", "hamstrings", ["glutes", "lower_back"]),
    (r"deadlift|rack pull", "hamstrings", ["glutes", "lower_back", "traps"]),
    (r"back extension|hyperextension|superman", "lower_back", ["glutes", "hamstrings"]),
    (r"squat|leg press|lunge|split squat|step up|step down|leg extension|hack|pistol|sissy|wall sit", "quadriceps", ["glutes"]),
    (r"shrug|upright row", "traps", ["shoulders"]),
    (r"face pull|rear delt|reverse fly|reverse pec", "shoulders", ["upper_back"]),
    (r"lateral raise|front raise|shoulder press|overhead press|military|arnold|landmine press|y raise", "shoulders", ["triceps"]),
    (r"pull ?up|chin ?up|pulldown|pullover|straight arm", "lats", ["biceps"]),
    (r"row|t-bar|seal", "upper_back", ["lats", "biceps"]),
    (r"bench|chest|pec|fly|flye|push ?up|press up|crossover|svend", "chest", ["triceps", "shoulders"]),
    (r"dip", "triceps", ["chest", "shoulders"]),
    (r"tricep|skull|pushdown|kickback|close grip|jm press|french press", "triceps", []),
    (r"reverse curl|wrist|farmer|grip|dead hang", "forearms", ["biceps"]),
    (r"curl", "biceps", ["forearms"]),
    (r"crunch|sit ?up|plank|leg raise|knee raise|russian twist|ab wheel|rollout|hollow|v-up|dead bug|"
     r"pallof|woodchop|oblique|side bend|toes to bar|mountain climber|bicycle|flutter|l-sit|ab ", "abdominals", []),
    (r"neck", "neck", []),
]
_COMPILED = [(re.compile(p), prim, sec) for p, prim, sec in RULES]


def classify(name: str) -> tuple[str | None, list[str]]:
    n = (name or "").lower()
    for rx, prim, sec in _COMPILED:
        if rx.search(n):
            return prim, sec
    return None, []
