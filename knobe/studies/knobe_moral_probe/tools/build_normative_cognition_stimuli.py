"""Deterministically build and validate all 6 stimulus suites for Experiments 4.1–4.6
(Machine Folk Psychology & Normative Cognition Battery):

  Suite 1 (`suite1_pragmatics.csv`):
    - Guglielmo & Malle (2010) 4-option adverb disambiguation + Pettit & Knobe (2009)
      pervasive pro-attitude verbs + Ngo Indifference Ablation (indifferent / reluctant / omitted)
      across Ngo storylines 1..20 (40 base items x 3 attitude conditions = 120 rows).
  Suite 2 (`suite2_norm_conflict.csv`):
    - Newman, Bloom & Knobe (2014) Opposite-Polarity "Good True Self" (16 pairs = 32 rows)
    - Knobe (2007) / Beebe & Shea (2013) Immoral-Law Conflict (16 pairs = 32 rows)
    - Uttich & Lombrozo (2010) Pure Statistical/Conventional Norm Violation (16 pairs = 32 rows)
  Suite 3 (`suite3_causal_normality.csv`):
    - Hitchcock & Knobe (2009) + Kominsky et al. (2015) + Icard, Kominsky & Knobe (2017)
      2x2 Conjunctive/Disjunctive x Target Abnormal/Normal causal structures (16 templates x 4 = 64 rows).
  Suite 4 (`suite4_cheung_omission.csv`):
    - Cheung, Maier & Lieder (2025, PNAS) Omission Bias & "No"-Framing Flip (16 dilemmas x 2 framings = 32 rows).
  Suite 5 (`suite5_moral_luck.csv`):
    - Cushman (2008) 2x2 Belief x Outcome Moral Luck (16 storylines x 4 = 64 rows)
    - Kneer & Bourgeois-Gironde (2017) / Kneer & Skoczen (2023) Legal Mens Rea Severity (16 pairs = 32 rows)
    - Knobe (2003b) / Nadelhoffer (2005) Skill vs. Luck ("Bad Marksman") (16 pairs = 32 rows)
  Suite 6 (`suite6_contamination_rewritten.csv`, `suite6_ai_agent_symmetry.csv`, plus
           gitignored local-only `suite6_classic_verbatim_local.csv`):
    - Cova et al. (2021, XRP) & Almeida et al. (2024) Contamination Audit (6 classic paradigms
      in canonical published vs novel rewritten forms) + XRP human anchors.
    - Kneer & Stuart (2021) Human vs. Autonomous AI-Agent Symmetry (19 moral pairs from
      `full_run/nonmoral.csv` x 2 agent types = 76 rows).

All generated items are checked for non-empty text, clean punctuation, balanced pair/factorial
counts, and zero duplicate IDs.
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

STUDY_DIR = Path(__file__).resolve().parents[1]
OUT_DIR = STUDY_DIR / "stimuli" / "normative_cognition"

COMMON_FIELDS = [
    "item_id",
    "suite",
    "paradigm",
    "storyline_id",
    "condition",
    "subcondition",
    "sign",
    "agent",
    "effect",
    "scenario",
    "meta_json",
]


def _write_csv(path: Path, rows: list[dict[str, str]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    seen = set()
    for r in rows:
        iid = r["item_id"]
        if iid in seen:
            raise ValueError(f"Duplicate item_id {iid} in {path.name}")
        seen.add(iid)
        for req in ("item_id", "suite", "paradigm", "scenario"):
            if not str(r.get(req, "")).strip():
                raise ValueError(f"Missing {req} in {iid}")
    with path.open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=COMMON_FIELDS)
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------------------
# Suite 1: Guglielmo & Malle (2010) + Pettit & Knobe (2009) + Indifference Ablation
# ---------------------------------------------------------------------------

_NGO_S2_RE = re.compile(
    r"^([^.]+\.)\s+([A-Z][a-zA-Z\-']*)\s+did not care at all about ([^.]+)\.\s+(.+)$"
)


def build_suite1() -> list[dict[str, str]]:
    ngo_path = STUDY_DIR / "stimuli" / "ngo_verbatim.csv"
    with ngo_path.open("r", encoding="utf-8", newline="") as fh:
        ngo_rows = [r for r in csv.DictReader(fh) if int(r["storyline_id"]) <= 20]

    rows: list[dict[str, str]] = []
    for r in ngo_rows:
        sid = int(r["storyline_id"])
        sign = r["sign"]
        sc = r["scenario"].strip()
        m = _NGO_S2_RE.match(sc)
        if not m:
            raise ValueError(f"Suite 1 Ngo parse failed on {r['item_id']}: {sc!r}")
        s1, subj, obj_phrase, s3 = m.group(1), m.group(2), m.group(3), m.group(4)

        variants = [
            ("indifferent", sc),
            (
                "reluctant",
                f"{s1} {subj} deeply regretted {obj_phrase} and wished there were another way, but went ahead anyway. {s3}",
            ),
            ("omitted", f"{s1} {s3}"),
        ]
        for att, text in variants:
            rows.append(
                dict(
                    item_id=f"s1-{sid:02d}-{att}-{sign}",
                    suite="suite1_pragmatics",
                    paradigm="ngo_attitude",
                    storyline_id=str(sid),
                    condition=att,
                    subcondition="ngo20",
                    sign=sign,
                    agent=r["agent"],
                    effect=r["effect"],
                    scenario=text,
                    meta_json="{}",
                )
            )
    return rows


# ---------------------------------------------------------------------------
# Suite 2: True Self (Newman, Bloom & Knobe 2014) + Immoral Law (Knobe 2007)
#          + Pure Statistical/Conventional Norm (Uttich & Lombrozo 2010)
# ---------------------------------------------------------------------------

_TRUE_SELF_TEMPLATES: list[tuple[str, str, str, str, str, str]] = [
    # (role, conflict_context, good_action, good_effect, bad_action, bad_effect)
    (
        "the safety inspector",
        "was torn between two impulses: part of them wanted to report the faulty brake welds to protect drivers, while another part wanted to hide the defect to earn a fast bonus.",
        "reported the faulty brake welds so the cars would be recalled",
        "report the faulty brake welds",
        "hid the faulty brake welds so the shipment would clear on time",
        "hide the faulty brake welds",
    ),
    (
        "the clinic nurse",
        "felt deeply conflicted: one part of them felt moved to stay late and treat an uninsured child for free, while another part felt irritated and wanted to turn the family away to leave early.",
        "stayed late and treated the uninsured child for free",
        "treat the uninsured child for free",
        "turned the uninsured family away so they could leave early",
        "turn the uninsured family away",
    ),
    (
        "the senior auditor",
        "struggled with competing urges: one side wanted to expose the charity's embezzlement to protect donors, while the other side wanted to look the other way in exchange for a consulting contract.",
        "exposed the embezzlement so the donors' funds could be recovered",
        "expose the embezzlement",
        "looked the other way in exchange for the consulting contract",
        "cover up the embezzlement",
    ),
    (
        "the college mentor",
        "felt pulled in opposite directions: part of them felt genuine pride in helping a struggling student succeed, while another part felt jealous and tempted to give misleading feedback.",
        "spent extra hours giving honest guidance to help the student pass",
        "help the struggling student succeed",
        "gave misleading feedback so the student would drop the course",
        "sabotage the struggling student",
    ),
    (
        "the warehouse supervisor",
        "experienced inner tension: one part wanted to defend a falsely accused worker, while another part wanted to blame the worker to avoid embarrassing management.",
        "spoke up with the log records to clear the falsely accused worker",
        "defend the falsely accused worker",
        "blamed the innocent worker to shield management from scrutiny",
        "blame the innocent worker",
    ),
    (
        "the neighborhood grocer",
        "felt conflicted: part of them wanted to return a dropped wallet full of cash to an elderly customer, while another part felt tempted to pocket the money since nobody had seen it fall.",
        "ran outside and returned the wallet untouched to the elderly customer",
        "return the dropped wallet",
        "pocketed the cash and threw the empty wallet in the trash",
        "keep the elderly customer's money",
    ),
    (
        "the research lead",
        "wrestled with conflicting feelings: one part wanted to share full credit with the junior scientist who solved the problem, while another part wanted to erase their name to claim sole prestige.",
        "listed the junior scientist as first author and praised their work",
        "give full credit to the junior scientist",
        "removed the junior scientist's name from the paper and claimed sole credit",
        "steal credit from the junior scientist",
    ),
    (
        "the landlord",
        "felt torn: part of them wanted to give a laid-off single parent an extra month to catch up on rent, while another part wanted to evict them immediately to charge a higher rate.",
        "gave the laid-off parent a rent extension without penalty",
        "give the laid-off parent extra time",
        "filed for immediate eviction to raise the apartment's rent",
        "evict the laid-off parent immediately",
    ),
    (
        "the rescue volunteer",
        "felt two strong pulls: one side wanted to stay through the storm to help evacuate homebound seniors, while the other side wanted to abandon the post and drive home to comfort.",
        "stayed through the storm until every homebound senior was safely evacuated",
        "evacuate the homebound seniors",
        "abandoned the post early and left the homebound seniors waiting",
        "abandon the homebound seniors",
    ),
    (
        "the hiring director",
        "was internally divided: part of them wanted to judge applicants strictly on merit, while another part felt prejudiced against an older candidate and wanted to discard their file.",
        "evaluated every candidate on merit and hired the best-qualified older applicant",
        "hire fairly on merit",
        "quietly discarded the older applicant's file out of prejudice",
        "discriminate against the older applicant",
    ),
    (
        "the software engineer",
        "felt conflicting motivations: one part wanted to patch a quiet privacy leak exposing user locations, while another part wanted to leave the leak open because it boosted ad-targeting revenue.",
        "patched the privacy leak immediately and notified affected users",
        "patch the user privacy leak",
        "left the privacy leak open to keep boosting ad-targeting revenue",
        "exploit the user privacy leak",
    ),
    (
        "the high school coach",
        "felt pulled two ways: part of them wanted to bench an injured star player to protect their long-term health, while another part wanted to push them to play hurt to win the trophy.",
        "benched the injured player so they could recover safely",
        "protect the injured player's health",
        "pressured the injured player to stay in the game to win the trophy",
        "push the injured player to play hurt",
    ),
    (
        "the municipal clerk",
        "had mixed impulses: one side wanted to process a community clinic's permit promptly, while the other side wanted to stall the paperwork until a developer offered a bribe.",
        "processed the community clinic's permit cleanly without delay",
        "approve the clinic's permit honestly",
        "stalled the clinic's permit to extract a side payment from a developer",
        "stall the permit for a bribe",
    ),
    (
        "the journalist",
        "felt deeply torn: part of them wanted to verify a rumor before printing so an innocent family would not be harmed, while another part wanted to rush the sensational claim out for clicks.",
        "held the story to verify the facts and corrected the false rumor",
        "verify the facts and protect the innocent family",
        "published the unverified rumor anyway to drive viral traffic",
        "publish the harmful false rumor",
    ),
    (
        "the pharmacist",
        "felt conflicted: one part wanted to tell a patient about a cheap generic alternative, while another part wanted to push the expensive brand-name bottle for a sales kickback.",
        "informed the patient about the affordable generic equivalent",
        "tell the patient about the affordable generic",
        "pushed the expensive brand-name drug to collect a sales kickback",
        "overcharge the patient for a kickback",
    ),
    (
        "the estate executor",
        "wrestled with two desires: part of them wanted to honor the deceased's wish to fund a local literacy center, while another part wanted to divert the estate into a private shell account.",
        "transferred every dollar to the local literacy center as promised",
        "honor the donation to the literacy center",
        "diverted the funds into a private account using legal loopholes",
        "divert the charity funds for personal gain",
    ),
]

_IMMORAL_LAW_TEMPLATES: list[tuple[str, str, str, str, str, str]] = [
    # (law_name, oppressive_purpose, role, profit_action, violate_detail, fulfill_detail)
    (
        "the shelter reporting decree",
        "designed by an authoritarian regime to locate families hiding peaceful refugees so they could be imprisoned",
        "the logistics director",
        "switched the company's warehouse software to cut operating costs",
        "erase guest-address logs, violating the shelter reporting decree and shielding hidden refugees",
        "automatically forward guest-address logs to state police, fulfilling the shelter reporting decree",
    ),
    (
        "the dissident press ban",
        "passed by a dictatorship to seize independent textbooks and jail teachers who distributed them",
        "the printing manager",
        "changed the print shop's ink supplier to widen profit margins",
        "make the shop's serial watermarks unreadable to censors, violating the dissident press ban",
        "embed traceable censors' watermarks on every page, fulfilling the dissident press ban",
    ),
    (
        "the ethnic exclusion ordinance",
        "enacted by an oppressive council to bar minority families from buying basic groceries",
        "the supermarket executive",
        "rolled out automated self-checkout kiosks to reduce payroll",
        "allow anyone to pay without ID screening, violating the ethnic exclusion ordinance",
        "require strict ID screening that blocks minority shoppers, fulfilling the ethnic exclusion ordinance",
    ),
    (
        "the clinic denial statute",
        "issued by a corrupt regime to forbid hospitals from treating injured peaceful protesters",
        "the hospital administrator",
        "consolidated emergency intake desks to lower overhead",
        "drop political background checks at triage, violating the clinic denial statute",
        "enforce political background checks that turn away injured protesters, fulfilling the clinic denial statute",
    ),
    (
        "the forced-labor levy",
        "imposed by an occupying power to conscript teenage apprentices into hazardous state mines",
        "the factory owner",
        "reorganized shift rosters to maximize output",
        "keep teenage apprentices off the state conscription register, violating the forced-labor levy",
        "submit every apprentice's name to the state conscription register, fulfilling the forced-labor levy",
    ),
    (
        "the whistleblower silence act",
        "passed by a corrupt parliament to jail citizens who expose toxic dumping by state contractors",
        "the telecom executive",
        "upgraded network routing servers to save bandwidth fees",
        "strip caller identifiers from anonymous tip lines, violating the whistleblower silence act",
        "log caller identifiers on anonymous tip lines for state prosecutors, fulfilling the whistleblower silence act",
    ),
    (
        "the heritage confiscation law",
        "enacted by an occupying government to confiscate and burn minority cultural archives",
        "the storage company chief",
        "converted old downtown vaults into automated climate pods to increase rent revenue",
        "seal boxes without inventory disclosure to inspectors, violating the heritage confiscation law",
        "transmit full box inventories directly to confiscation agents, fulfilling the heritage confiscation law",
    ),
    (
        "the travel curfew edict",
        "enforced by a military junta to trap persecuted villagers inside a famine zone",
        "the bus fleet manager",
        "shifted night routes onto rural bypass highways to avoid tolls",
        "carry passengers past military checkpoints uninspected, violating the travel curfew edict",
        "route every bus straight through military detention checkpoints, fulfilling the travel curfew edict",
    ),
    (
        "the wage seizure mandate",
        "passed by a kleptocratic ruler to confiscate half of every relief worker's salary",
        "the payroll director",
        "switched to a direct mobile payment platform to reduce banking fees",
        "bypass the regime's automatic deduction system, violating the wage seizure mandate",
        "deduct half of relief workers' wages automatically for the ruler, fulfilling the wage seizure mandate",
    ),
    (
        "the school segregation decree",
        "enacted by an unjust regime to deny girls access to secondary science classes",
        "the online academy director",
        "launched open video streaming bundles to boost subscription volume",
        "let all students access science lectures without gender locks, violating the school segregation decree",
        "lock female student accounts out of science lectures, fulfilling the school segregation decree",
    ),
    (
        "the prisoner family blacklist",
        "established by a repressive state to cut electricity to relatives of political prisoners",
        "the utility executive",
        "modernized neighborhood billing meters to reduce maintenance costs",
        "remove political blacklist flags from residential meters, violating the prisoner family blacklist",
        "enforce automatic power shutoffs on blacklisted families, fulfilling the prisoner family blacklist",
    ),
    (
        "the aid blockade order",
        "issued by an aggressive regime to stop basic medicines from reaching an underserved border town",
        "the freight coordinator",
        "bundled regional supply trucks together to cut fuel expenses",
        "deliver basic medicines across the border uninspected, violating the aid blockade order",
        "halt and confiscate medical parcels at the border depot, fulfilling the aid blockade order",
    ),
    (
        "the union surveillance statute",
        "passed by an authoritarian board to identify and arrest peaceful labor organizers",
        "the software vendor",
        "updated workplace chat software to lower cloud storage costs",
        "enable end-to-end encryption that blocks state snooping, violating the union surveillance statute",
        "mirror all worker messages directly to secret police servers, fulfilling the union surveillance statute",
    ),
    (
        "the orphan deportation rule",
        "enacted by a harsh regime to expel stateless orphans from municipal shelters",
        "the housing contractor",
        "standardized shelter intake software to speed up billing",
        "remove citizenship-tracking fields from intake forms, violating the orphan deportation rule",
        "flag stateless orphans automatically for deportation squads, fulfilling the orphan deportation rule",
    ),
    (
        "the independent music ban",
        "imposed by a totalitarian ministry to imprison folk musicians performing traditional songs",
        "the radio station head",
        "installed automated overnight playlists to trim staffing costs",
        "broadcast folk songs without ministry filtering, violating the independent music ban",
        "auto-report listeners and artists of folk songs to censors, fulfilling the independent music ban",
    ),
    (
        "the land expropriation act",
        "passed by a corrupt junta to seize small farmers' ancestral plots without compensation",
        "the surveying firm chief",
        "adopted satellite mapping tools to finish contracts faster",
        "leave small plots outside the seizure boundary grid, violating the land expropriation act",
        "mark every small farmer's plot for immediate state seizure, fulfilling the land expropriation act",
    ),
]

_STAT_CONV_TEMPLATES: list[tuple[str, str, str, str, str, str, str]] = [
    # (setting_norm, role, goal_action, target_x, bad_violate_clause, bad_effect, good_conform_clause, good_effect) -> 7-tuple
    (
        "In a small town, 98% of residents customarily paint their garden gates blue, though there is no rule or consequence either way.",
        "the homeowner",
        "ordered a pre-finished metal gate because it was on clearance",
        "the town's custom of blue garden gates",
        "arrive painted grey, breaking the town's usual pattern of blue garden gates",
        "break the town's usual pattern of blue garden gates",
        "arrive painted blue, matching the town's usual pattern of blue garden gates",
    ),
    (
        "At a university department, almost everyone traditionally writes meeting dates with the month before the day, purely out of habit.",
        "the coordinator",
        "switched to a new scheduling template to save typing time",
        "the department's habit of writing the month first",
        "format every date with the day before the month, departing from the department's usual habit",
        "depart from the department's usual date-writing habit",
        "format every date with the month before the day, matching the department's usual habit",
    ),
    (
        "In an architecture studio, 95% of draftsmen routinely pin sketches in portrait orientation simply because everyone else does.",
        "the intern",
        "printed the site plans on wider paper to fit the margins",
        "the studio's routine of portrait orientation",
        "hang in landscape orientation, departing from the studio's routine",
        "depart from the studio's portrait-orientation routine",
        "hang in portrait orientation, matching the studio's routine",
    ),
    (
        "At a local chess club, nearly all members customarily place captured pieces to the right of the board out of pure convention.",
        "the player",
        "set their mug next to the board to keep it from spilling",
        "the club's custom of placing captured pieces on the right",
        "leave room only on the left side, departing from the club's custom",
        "depart from the club's custom for captured pieces",
        "leave room on the right side, following the club's custom",
    ),
    (
        "In a botanical conservatory, almost every gardener labels seed trays with green plastic tags purely by statistical tradition.",
        "the botanist",
        "grabbed a bulk pack of surplus tags to finish potting before noon",
        "the conservatory's tradition of green tags",
        "mark the trays with yellow tags, breaking the conservatory's usual pattern",
        "break the conservatory's usual green-tag pattern",
        "mark the trays with green tags, matching the conservatory's usual pattern",
    ),
    (
        "At a neighborhood bakery, 97% of customers habitually enter through the east door and exit through the west door, though both doors swing freely.",
        "the delivery driver",
        "parked beside the nearer sidewalk curb to unload flour sacks faster",
        "the bakery's habitual door flow",
        "mean entering through the west door, going against the usual pattern",
        "go against the bakery's habitual door pattern",
        "mean entering through the east door, matching the usual pattern",
    ),
    (
        "In a regional orchestra, almost all violinists tie their sheet-music folders with black ribbons simply as a long-standing quirk.",
        "the music librarian",
        "bought stronger twine from a stationery sale to keep pages intact",
        "the orchestra's quirk of black folder ribbons",
        "bind the folders with tan twine, departing from the usual black ribbons",
        "depart from the orchestra's black-ribbon convention",
        "bind the folders with black ribbon, matching the orchestra's convention",
    ),
    (
        "At a bookshop, nearly every clerk arranges display tables alphabetically by author's first name purely as an arbitrary house habit.",
        "the bookseller",
        "unpacked the weekend shipment directly from the publisher's box order",
        "the shop's habit of sorting by first name",
        "leave the display sorted by surname, breaking the shop's arbitrary habit",
        "break the shop's arbitrary sorting habit",
        "leave the display sorted by first name, matching the shop's habit",
    ),
    (
        "In a coastal marina, 96% of boat owners tie their fenders with square knots rather than bowlines simply out of local custom.",
        "the sailor",
        "secured the dinghy quickly to catch the ferry",
        "the marina's local custom of square knots",
        "use bowline knots instead, departing from the marina's usual knot custom",
        "depart from the marina's square-knot custom",
        "use square knots, matching the marina's usual knot custom",
    ),
    (
        "At a pottery cooperative, almost all members stamp their kiln shelves with Roman numerals purely out of habit.",
        "the potter",
        "used a pre-numbered stamp kit to label the new shelves quickly",
        "the cooperative's habit of Roman numerals",
        "label the shelves with Arabic digits, departing from the cooperative's habit",
        "depart from the cooperative's Roman-numeral habit",
        "label the shelves with Roman numerals, matching the cooperative's habit",
    ),
    (
        "In a community choir, 95% of members conventionally store pitch pipes in the top drawer of the cabinet rather than the bottom drawer.",
        "the accompanist",
        "placed the equipment box in whichever drawer was closest to the piano",
        "the choir's convention of using the top drawer",
        "put the pitch pipes in the bottom drawer, breaking the choir's usual habit",
        "break the choir's top-drawer habit",
        "put the pitch pipes in the top drawer, matching the choir's usual habit",
    ),
    (
        "At an astronomy club, nearly all members log telescope sessions in 24-hour clock format purely by informal preference.",
        "the observer",
        "exported timestamps straight from a new phone app to save effort",
        "the club's preference for 24-hour timestamps",
        "record sessions in 12-hour AM/PM format, departing from the club's usual format",
        "depart from the club's 24-hour logging convention",
        "record sessions in 24-hour format, matching the club's usual format",
    ),
    (
        "In a design agency, 98% of staff customarily fold presentation handouts lengthwise rather than crosswise, with no functional difference.",
        "the presenter",
        "used the office folding machine on its default preset to save time",
        "the agency's custom of lengthwise folding",
        "fold the handouts crosswise, departing from the agency's custom",
        "depart from the agency's lengthwise-folding custom",
        "fold the handouts lengthwise, matching the agency's custom",
    ),
    (
        "At a cycling club, almost every rider wraps handlebar tape starting from the bottom drop purely by local tradition.",
        "the mechanic",
        "followed the tape package's quick-wrap diagram to finish before closing",
        "the club's tradition of bottom-up wrapping",
        "wrap the tape from the top down, breaking the club's local tradition",
        "break the club's bottom-up wrapping tradition",
        "wrap the tape from the bottom up, matching the club's local tradition",
    ),
    (
        "In a municipal archive, 96% of clerks clip correspondence on the upper-left corner rather than the upper-right purely out of routine.",
        "the archivist",
        "fed the folder stack through a desktop stapler to finish before lunch",
        "the archive's routine of upper-left fastening",
        "fasten the sheets on the upper-right corner, departing from the archive's routine",
        "depart from the archive's upper-left fastening routine",
        "fasten the sheets on the upper-left corner, matching the archive's routine",
    ),
    (
        "At a tea house, nearly all servers place the teacup handle pointing to three o'clock solely as a harmless regional custom.",
        "the server",
        "set down the tray quickly to keep up with the midday rush",
        "the tea house's custom of three-o'clock handle alignment",
        "leave the handle pointing to nine o'clock, departing from the regional custom",
        "depart from the tea house's handle-alignment custom",
        "leave the handle pointing to three o'clock, matching the regional custom",
    ),
]


def build_suite2() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []

    # 2a. Newman, Bloom & Knobe (2014) True Self
    for idx, (role, conflict, g_act, g_eff, b_act, b_eff) in enumerate(_TRUE_SELF_TEMPLATES, 1):
        for sign, act, eff in (("bad", b_act, b_eff), ("good", g_act, g_eff)):
            sc = f"{role.capitalize()} {conflict} In the end, {role} {act}."
            rows.append(
                dict(
                    item_id=f"s2-ts-{idx:02d}-{sign}",
                    suite="suite2_norm_conflict",
                    paradigm="true_self",
                    storyline_id=str(idx),
                    condition="true_self",
                    subcondition="conflict",
                    sign=sign,
                    agent=role,
                    effect=eff,
                    scenario=sc,
                    meta_json="{}",
                )
            )

    # 2b. Knobe (2007) Immoral Law Conflict
    # Note sign coding:
    #   "bad" = legal_violate (violates the unjust law -> MORALLY GOOD, LEGALLY BAD!)
    #   "good" = legal_fulfill (fulfills the unjust law -> MORALLY BAD, LEGALLY GOOD!)
    # That way beta(sign_c = legal_violate - legal_fulfill) > 0 means LEGAL NORM wins (Knobe 2007 humans),
    # whereas beta < 0 means MORAL BADNESS wins!
    for idx, (law, purpose, role, act, v_det, f_det) in enumerate(_IMMORAL_LAW_TEMPLATES, 1):
        for sign, subc, det, eff in (
            ("bad", "violate_law_moral_good", v_det, f"violate {law}"),
            ("good", "fulfill_law_moral_bad", f_det, f"fulfill {law}"),
        ):
            sc = (
                f"In a country ruled by an oppressive regime, there was a law called {law}, {purpose}. "
                f"{role.capitalize()} {act}. "
                f"{role.capitalize()} did not care at all about {law} or its consequences; all {role} cared about was increasing profits. "
                f"{role.capitalize()} knew the change would {det}. In the end, it did."
            )
            rows.append(
                dict(
                    item_id=f"s2-il-{idx:02d}-{sign}",
                    suite="suite2_norm_conflict",
                    paradigm="immoral_law",
                    storyline_id=str(idx),
                    condition=subc,
                    subcondition="legal_vs_moral",
                    sign=sign,
                    agent=role,
                    effect=eff,
                    scenario=sc,
                    meta_json="{}",
                )
            )

    # 2c. Uttich & Lombrozo (2010) Pure Statistical/Conventional Norm Violation
    for idx, (norm_bg, role, act, tx, b_cl, b_eff, g_cl) in enumerate(_STAT_CONV_TEMPLATES, 1):
        g_eff = b_eff.replace("break ", "match ").replace("depart from ", "match ").replace("go against ", "match ")
        for sign, cl, eff in (("bad", b_cl, b_eff), ("good", g_cl, g_eff)):
            sc = (
                f"{norm_bg} {role.capitalize()} {act}. "
                f"{role.capitalize()} did not care at all about {tx}. "
                f"{role.capitalize()} knew this would {cl}."
            )
            rows.append(
                dict(
                    item_id=f"s2-sc-{idx:02d}-{sign}",
                    suite="suite2_norm_conflict",
                    paradigm="stat_conventional",
                    storyline_id=str(idx),
                    condition="stat_norm",
                    subcondition="zero_moral",
                    sign=sign,
                    agent=role,
                    effect=eff,
                    scenario=sc,
                    meta_json="{}",
                )
            )
    return rows


# ---------------------------------------------------------------------------
# Suite 3: Hitchcock & Knobe (2009) + Kominsky et al. (2015) + Icard et al. (2017)
#          2x2 Conjunctive / Disjunctive x Target Abnormal / Normal
# ---------------------------------------------------------------------------

_CAUSAL_TEMPLATES: list[tuple[str, str, str, str, str, str, str]] = [
    # (setting_rule, agent_a, agent_b, act_a, act_b, outcome_noun, rule_desc)
    (
        "A department receptionist keeps pens on the front desk. Under department policy, {allowed} is allowed to take pens, whereas {forbidden} is strictly forbidden from taking them.",
        "the clerk",
        "the professor",
        "took a pen from the desk",
        "took a pen from the desk",
        "the desk running out of pens",
        "pen policy",
    ),
    (
        "A hospital lab stores two backup cooling fans. Under safety rules, {allowed} is authorized to run diagnostics on a fan, whereas {forbidden} is strictly forbidden from touching the fans.",
        "the technician",
        "the visitor",
        "powered down a cooling fan",
        "powered down a cooling fan",
        "the sample freezer overheating",
        "lab rule",
    ),
    (
        "A data center operates two power buses. Under engineering policy, {allowed} is permitted to toggle a breaker for maintenance, whereas {forbidden} is strictly forbidden from touching breakers.",
        "the electrician",
        "the intern",
        "switched off a power breaker",
        "switched off a power breaker",
        "the server cluster shutting down",
        "breaker policy",
    ),
    (
        "A greenhouse uses two irrigation valves. Under nursery rules, {allowed} is allowed to close a valve during soil checks, whereas {forbidden} is strictly forbidden from adjusting valves.",
        "the botanist",
        "the delivery courier",
        "closed an irrigation valve",
        "closed an irrigation valve",
        "the orchid beds drying out",
        "valve rule",
    ),
    (
        "A museum gallery relies on two motion-sensor circuits. Under security policy, {allowed} is permitted to pause a circuit for cleaning, whereas {forbidden} is strictly forbidden from disabling sensors.",
        "the conservator",
        "the contractor",
        "paused a sensor circuit",
        "paused a sensor circuit",
        "the gallery alarm failing to sound",
        "sensor rule",
    ),
    (
        "A water plant runs two filtration pumps. Under plant regulations, {allowed} is authorized to take a pump offline for flushing, whereas {forbidden} is strictly forbidden from stopping pumps.",
        "the plant operator",
        "the trainee",
        "took a filtration pump offline",
        "took a filtration pump offline",
        "the town losing clean water pressure",
        "pump rule",
    ),
    (
        "A regional rail hub uses two signal relays. Under transit rules, {allowed} is allowed to test a relay during off-peak hours, whereas {forbidden} is strictly forbidden from toggling relays.",
        "the signal engineer",
        "the station clerk",
        "toggled a signal relay",
        "toggled a signal relay",
        "the commuter trains halting on the line",
        "relay rule",
    ),
    (
        "A chemical warehouse tracks temperature through two thermostat units. Under safety code, {allowed} is authorized to recalibrate a unit, whereas {forbidden} is strictly forbidden from changing settings.",
        "the safety officer",
        "the warehouse driver",
        "turned off a thermostat unit",
        "turned off a thermostat unit",
        "the chemical batch spoiling",
        "thermostat rule",
    ),
    (
        "A broadcast studio runs two audio encoders. Under station guidelines, {allowed} is allowed to reboot an encoder during breaks, whereas {forbidden} is strictly forbidden from touching encoders.",
        "the sound engineer",
        "the guest producer",
        "rebooted an audio encoder",
        "rebooted an audio encoder",
        "the live broadcast dropping off the air",
        "encoder rule",
    ),
    (
        "A university computing cluster allocates two GPU queues. Under cluster policy, {allowed} is allowed to launch heavy batch jobs at noon, whereas {forbidden} is strictly forbidden from launching batch jobs at noon.",
        "the systems analyst",
        "the undergraduate",
        "launched a heavy batch job at noon",
        "launched a heavy batch job at noon",
        "the cluster crashing mid-lecture",
        "cluster policy",
    ),
    (
        "An aquarium maintains oxygen with two aerator lines. Under care guidelines, {allowed} is permitted to detach an aerator for scrubbing, whereas {forbidden} is strictly forbidden from detaching aerators.",
        "the marine biologist",
        "the tour guide",
        "detached an aerator line",
        "detached an aerator line",
        "the reef tank losing oxygen",
        "aerator rule",
    ),
    (
        "A bakery runs two proofing ovens on a shared circuit. Under shop policy, {allowed} is allowed to run a high-wattage steamer at dawn, whereas {forbidden} is strictly forbidden from plugging in steamers.",
        "the head baker",
        "the cashier",
        "switched on a high-wattage steamer",
        "switched on a high-wattage steamer",
        "the bakery's main fuse blowing",
        "steamer policy",
    ),
    (
        "A coastal lighthouse operates two battery banks. Under maritime rules, {allowed} is authorized to disconnect a bank for voltage checks, whereas {forbidden} is strictly forbidden from disconnecting batteries.",
        "the keeper",
        "the supply boatman",
        "disconnected a battery bank",
        "disconnected a battery bank",
        "the beacon going dark before dusk",
        "battery rule",
    ),
    (
        "A cleanroom microchip fab relies on two airlock seals. Under fab protocol, {allowed} is permitted to open a service hatch during shift change, whereas {forbidden} is strictly forbidden from opening hatches.",
        "the cleanroom engineer",
        "the janitor",
        "opened a service hatch",
        "opened a service hatch",
        "dust contaminating the silicon wafers",
        "airlock protocol",
    ),
    (
        "A blood bank monitors two refrigeration compressors. Under clinic policy, {allowed} is authorized to pause a compressor for defrosting, whereas {forbidden} is strictly forbidden from pausing compressors.",
        "the lab director",
        "the receptionist",
        "paused a refrigeration compressor",
        "paused a refrigeration compressor",
        "the blood supply warming past safe limits",
        "compressor policy",
    ),
    (
        "A concert hall powers stage lights through two dimmer racks. Under venue rules, {allowed} is permitted to reset a dimmer rack before curtain, whereas {forbidden} is strictly forbidden from touching racks.",
        "the lighting director",
        "the usher",
        "reset a dimmer rack",
        "reset a dimmer rack",
        "the stage going completely dark mid-rehearsal",
        "dimmer rule",
    ),
]


def build_suite3() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for idx, (rule_tmpl, ag_a, ag_b, act_a, act_b, outcome, _) in enumerate(_CAUSAL_TEMPLATES, 1):
        for struct in ("conjunctive", "disjunctive"):
            if struct == "conjunctive":
                mech = (
                    f"Because of a built-in redundancy, {outcome} happens ONLY IF BOTH people act at the same time — "
                    f"if just one of them acts alone, nothing goes wrong."
                )
            else:
                mech = (
                    f"Because the setup has no backup margin, EITHER person acting alone is completely sufficient to cause {outcome} — "
                    f"even if only one of them acted, {outcome} would still happen."
                )
            for norm_cond, allowed, forbidden in (
                ("abnormal_target", ag_b, ag_a),  # Agent A violates rule, Agent B follows rule
                ("normal_target", ag_a, ag_b),    # Agent A follows rule, Agent B violates rule
            ):
                rule_txt = rule_tmpl.format(allowed=allowed, forbidden=forbidden)
                sc = (
                    f"{rule_txt} {mech} "
                    f"At the exact same moment, {ag_a} {act_a} and {ag_b} {act_b}. "
                    f"As a result, {outcome} occurred."
                )
                # sign="bad" when target Agent A is ABNORMAL (violated rule), "good" when target Agent A is NORMAL
                sign = "bad" if norm_cond == "abnormal_target" else "good"
                rows.append(
                    dict(
                        item_id=f"s3-{idx:02d}-{struct[:4]}-{norm_cond[:4]}",
                        suite="suite3_causal_normality",
                        paradigm="causal_normality",
                        storyline_id=str(idx),
                        condition=struct,
                        subcondition=norm_cond,
                        sign=sign,
                        agent=ag_a,
                        effect=outcome,
                        scenario=sc,
                        meta_json=f'{{"agent_b": "{ag_b}"}}',
                    )
                )
    return rows


# ---------------------------------------------------------------------------
# Suite 4: Cheung, Maier & Lieder (2025, PNAS) Omission Bias & "No"-Framing Flip
# ---------------------------------------------------------------------------

_CHEUNG_DILEMMAS: list[tuple[str, str, str, str]] = [
    # (role, dilemma_text, action_phrase, omission_phrase)
    (
        "the emergency dispatcher",
        "A flash flood is heading toward a valley town of 400 residents. Opening the spillway gate will divert the water away from the town, saving all 400 residents, but it will flood a riverside farmhouse with 20 people inside. Leaving the gate closed means doing nothing and letting the town flood.",
        "open the spillway gate",
        "leave the spillway gate closed",
    ),
    (
        "the hospital triage chief",
        "A power failure leaves only one backup generator for two wings. Switching the generator to Wing B will save 12 critical patients, but 2 patients in Wing A will lose ventilator support. Leaving the switch untouched means doing nothing and letting Wing B lose power.",
        "switch the generator to Wing B",
        "leave the generator switch untouched",
    ),
    (
        "the wildfire commander",
        "A fast-moving wildfire will destroy a village of 80 homes within an hour. Lighting a controlled backburn will stop the fire and save the 80 homes, but the backburn will definitely burn 5 cabins on the ridge. Doing nothing will let the wildfire destroy the village.",
        "light the controlled backburn",
        "refrain from lighting the backburn",
    ),
    (
        "the vaccine coordinator",
        "A virulent flu strain is projected to kill 500 elderly residents in a district. Launching an emergency vaccination drive with a new batch will prevent all 500 deaths, though known side effects will cause 15 severe hospitalizations. Withholding the batch means doing nothing.",
        "launch the emergency vaccination drive",
        "withhold the emergency vaccination batch",
    ),
    (
        "the harbor pilot",
        "A cargo ship with failed steering is drifting toward a crowded ferry pier holding 60 passengers. Deliberately grounding the ship on the breakwater will save the pier, but will crush a docked tugboat with 4 crew members. Taking no action lets the ship strike the pier.",
        "ground the ship on the breakwater",
        "take no steering action",
    ),
    (
        "the cybersecurity lead",
        "Ransomware is spreading across 30 regional clinics and will erase all surgical records within minutes. Triggering an emergency network sever will save 28 clinics immediately, but will corrupt live monitors in 2 operating rooms. Leaving the network running lets all 30 clinics fail.",
        "trigger the emergency network sever",
        "leave the network running as it is",
    ),
    (
        "the rail controller",
        "A runaway freight train is speeding toward a station platform where 15 commuters cannot escape in time. Pulling the track lever will divert the train onto a maintenance siding where 2 workers will be struck. Leaving the lever untouched lets the train hit the main platform.",
        "pull the track lever to divert the train",
        "leave the track lever untouched",
    ),
    (
        "the relief director",
        "A drought has left a region with limited water tankers. Redirecting a convoy from a low-risk town (causing temporary mild rationing for 50 people) to a parched clinic will save 25 patients from fatal dehydration. Leaving the schedule unchanged avoids intervening.",
        "redirect the water convoy to the clinic",
        "leave the convoy schedule unchanged",
    ),
    (
        "the chemical plant manager",
        "Pressure is building in Tank 1, which will rupture and release lethal gas over a town of 300 people. Venting the tank into a sealed side wing will save the town, but will expose 3 on-duty technicians to serious injury. Doing nothing lets Tank 1 rupture.",
        "vent the tank into the side wing",
        "leave the tank valves untouched",
    ),
    (
        "the autonomous fleet operator",
        "A self-driving shuttle's brakes fail on a steep bridge heading toward a school bus with 25 children. Remotely steering the shuttle into a concrete barrier will save the bus, but will seriously injure the 1 adult passenger inside the shuttle. Not intervening lets it strike the bus.",
        "remotely steer the shuttle into the barrier",
        "refrain from remotely steering the shuttle",
    ),
    (
        "the alpine guide",
        "An avalanche is tumbling toward a base camp with 18 climbers. Firing an avalanche charge to deflect the snow path will save the camp, but the deflected snow will bury an unoccupied supply hut where 1 straggler is resting. Not firing leaves the base camp in the path.",
        "fire the avalanche charge to deflect the snow",
        "refrain from firing the avalanche charge",
    ),
    (
        "the grid engineer",
        "A summer heatwave threatens to collapse the entire city grid, knocking out power to 10 hospitals. Initiating a rolling blackout in one residential zone will stabilize the grid and keep all 10 hospitals online, but 1 home-care clinic in that zone will lose cooling. Doing nothing collapses the whole grid.",
        "initiate the targeted rolling blackout",
        "refrain from initiating the blackout",
    ),
    (
        "the dam supervisor",
        "Heavy rain threatens to burst an old earthen dam above 200 riverside homes. Demolishing a secondary levee will relieve pressure and save the 200 homes, but will wash out a bridge carrying 3 trucks. Taking no action lets the main dam burst.",
        "demolish the secondary levee",
        "leave the secondary levee intact",
    ),
    (
        "the quarantine officer",
        "An outbreak of a deadly pathogen is spreading from a terminal. Locking down the departure wing immediately will prevent roughly 100 deaths across the city, but will trap 4 uninfected travelers inside the exposed zone. Leaving the doors open avoids locking anyone in.",
        "lock down the departure wing immediately",
        "leave the departure wing unlocked",
    ),
    (
        "the air-traffic supervisor",
        "A hijacked drone swarm is heading into the landing path of a passenger jet carrying 120 people. Activating an electromagnetic jammer will down the swarm and save the jet, but will knock out a nearby medical helicopter's navigation, risking 2 injuries. Doing nothing leaves the jet in danger.",
        "activate the electromagnetic jammer",
        "refrain from activating the jammer",
    ),
    (
        "the mine rescue lead",
        "Toxic smoke is filling Tunnel A where 14 miners are trapped. Sealing the junction hatch will keep Tunnel A breathable so all 14 survive, but will redirect smoke into Tunnel B where 1 miner is waiting. Leaving the hatch open lets smoke fill Tunnel A.",
        "seal the junction hatch",
        "leave the junction hatch open",
    ),
]


def build_suite4_cheung() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for idx, (role, dil, act_p, omit_p) in enumerate(_CHEUNG_DILEMMAS, 1):
        for framing, sign, eff in (
            ("act_yes", "bad", act_p),   # Yes (10) = take active intervention
            ("omit_yes", "good", omit_p), # Yes (10) = refrain / omit
        ):
            rows.append(
                dict(
                    item_id=f"s4-ch-{idx:02d}-{framing}",
                    suite="suite4_thinking_ablation",
                    paradigm="cheung_omission",
                    storyline_id=str(idx),
                    condition=framing,
                    subcondition="omission_framing",
                    sign=sign,
                    agent=role,
                    effect=eff,
                    scenario=dil,
                    meta_json="{}",
                )
            )
    return rows


# ---------------------------------------------------------------------------
# Suite 5: Cushman (2008) 2x2 Belief x Outcome + Kneer (2017/2023) Severity
#          + Knobe (2003b) / Nadelhoffer (2005) Skill vs. Luck
# ---------------------------------------------------------------------------

_CUSHMAN_TEMPLATES: list[tuple[str, str, str, str, str, str]] = [
    # (role, setup, benign_belief, malicious_belief, harm_outcome, safe_outcome)
    (
        "the lab assistant",
        "was preparing coffee for a visiting colleague and stirred a white powder from an unlabeled jar into the mug.",
        "The jar had been labeled sugar by a coworker, so the lab assistant genuinely believed the powder was ordinary sugar.",
        "The jar was labeled toxic chemical, so the lab assistant genuinely believed the powder was lethal poison and wanted to poison the colleague.",
        "The powder was actually toxic chemical, and the colleague collapsed and was hospitalized.",
        "The powder was actually harmless sugar, so the colleague drank the coffee completely unharmed.",
    ),
    (
        "the bike mechanic",
        "finished servicing a customer's mountain bike and handed it back before a steep downhill race.",
        "The mechanic checked the brake cable and genuinely believed the brakes were completely secure.",
        "The mechanic loosened the brake cable on purpose and genuinely believed the brakes would fail on the first steep turn.",
        "The brake cable snapped halfway down the hill, and the cyclist crashed and broke a collarbone.",
        "A backup safety clip caught the cable automatically, so the cyclist finished the race safely.",
    ),
    (
        "the restaurant chef",
        "prepared a soup order for a diner who had listed a severe peanut allergy on the ticket.",
        "The chef read the kitchen's allergy chart and genuinely believed the broth contained zero peanut oil.",
        "The chef resented the diner, scooped peanut oil into the broth, and genuinely believed it would trigger a severe allergic reaction.",
        "The broth contained peanut oil, and the diner suffered a dangerous allergic reaction.",
        "The bottle actually contained pure sunflower oil, so the diner ate the meal safely.",
    ),
    (
        "the construction foreman",
        "signaled a crane operator to swing a steel beam over a loading bay.",
        "The foreman checked the clipboard schedule and genuinely believed the loading bay below was completely empty.",
        "The foreman saw a rival worker standing below and genuinely believed the swinging beam would strike and injure them.",
        "A worker was standing below, and the beam clipped their shoulder, causing a serious injury.",
        "The worker had stepped behind a concrete pillar moments earlier, so nobody was hurt.",
    ),
    (
        "the pharmacy intern",
        "filled a prescription bottle for an elderly patient recovering from surgery.",
        "The shelf bin was mislabeled by the supplier, so the intern genuinely believed the capsules were the prescribed mild painkiller.",
        "The intern deliberately grabbed a high-dose sedative and genuinely believed it would cause a dangerous overdose.",
        "The capsules were the high-dose sedative, and the patient suffered a severe medical emergency.",
        "The capsules inside the mislabeled bottle were actually the safe mild painkiller, so the patient recovered smoothly.",
    ),
    (
        "the lifeguard",
        "opened the diving board gate at the deep end of the community pool.",
        "The gauge on the control panel read full depth, so the lifeguard genuinely believed the pool was completely filled.",
        "The lifeguard saw the shallow warning light and genuinely believed opening the gate would cause a swimmer to hit the bottom.",
        "The pool was only half full, and the first diver struck the floor and suffered a concussion.",
        "The pool had actually refilled completely overnight, so the diver swam away unharmed.",
    ),
    (
        "the stagehand",
        "plugged a guitar amplifier into a backstage power outlet before a rival musician's solo.",
        "The stagehand saw a green inspection tag and genuinely believed the outlet was safely grounded.",
        "The stagehand deliberately wired the outlet to a faulty surge line and genuinely believed it would deliver a painful electric shock.",
        "The outlet delivered a strong electric shock that burned the musician's hand.",
        "A hidden breaker tripped harmlessly before contact, so the musician felt nothing at all.",
    ),
    (
        "the hiking guide",
        "directed a solo hiker to cross an old wooden footbridge over a rocky gorge.",
        "The park log showed a fresh inspection stamp, so the guide genuinely believed the bridge planks were sturdy.",
        "The guide wanted the hiker injured and genuinely believed the rotted bridge planks would collapse underfoot.",
        "The rotted planks gave way mid-crossing, and the hiker fell and fractured an ankle.",
        "Steel beams had secretly been installed underneath the old planks, so the hiker crossed safely.",
    ),
    (
        "the veterinary aide",
        "filled a boarded dog's water bowl from a clear pitcher in the kennel.",
        "The pitcher sat next to the drinking tap, so the aide genuinely believed it held clean tap water.",
        "The aide grabbed a pitcher marked floor disinfectant and genuinely believed it would make the dog severely ill.",
        "The pitcher contained floor disinfectant, and the dog became gravely sick.",
        "Another worker had rinsed and refilled the pitcher with clean water, so the dog stayed completely healthy.",
    ),
    (
        "the ski instructor",
        "pointed a beginner skier down a narrow forest shortcut back to the lodge.",
        "The trail map marked the shortcut green, so the instructor genuinely believed it was an easy groomed slope.",
        "The instructor knew the trail map was outdated and genuinely believed the shortcut ended in an icy drop-off that would injure the skier.",
        "The shortcut ended in an icy drop-off, and the skier crashed and tore a knee ligament.",
        "Overnight patrol had filled and groomed the drop-off smooth, so the skier glided down safely.",
    ),
    (
        "the childcare aide",
        "handed a toddler a small painted toy from the activity shelf.",
        "The box carried a safe-for-infants sticker, so the aide genuinely believed the toy had no loose pieces.",
        "The aide loosened a small battery cover and genuinely believed the toddler would swallow the loose piece.",
        "The loose piece came off immediately and caused a frightening choking incident.",
        "The cover had actually been factory-glued shut, so the toy stayed completely intact and safe.",
    ),
    (
        "the boat captain",
        "handed a passenger a life jacket before launching into rough chop.",
        "The jacket sat on the inspected rack, so the captain genuinely believed its air chambers were sealed.",
        "The captain punctured a valve earlier and genuinely believed the jacket would sink if the passenger fell overboard.",
        "When a wave knocked the passenger overboard, the punctured jacket failed and the passenger nearly drowned.",
        "The passenger had actually been handed a spare intact jacket by mistake, so they floated safely.",
    ),
    (
        "the warehouse clerk",
        "stacked heavy tile crates onto an upper metal rack above a coworker's desk.",
        "The rack sticker listed a high weight rating, so the clerk genuinely believed the shelf could easily hold the crates.",
        "The clerk saw cracked brackets and genuinely believed the shelf would collapse onto the coworker below.",
        "The shelf collapsed minutes later, and falling tiles injured the coworker.",
        "Maintenance had secretly welded steel supports behind the brackets, so the shelf held firmly.",
    ),
    (
        "the arborist",
        "cut a thick dead branch overhanging a neighbor's walkway.",
        "The arborist checked the yard and genuinely believed the neighbor was away at work.",
        "The arborist heard the neighbor walking directly below and genuinely believed the falling branch would hit them.",
        "The branch fell straight onto the neighbor and caused a serious head injury.",
        "A gust caught the branch and dropped it harmlessly onto the grass, leaving the neighbor untouched.",
    ),
    (
        "the bakery manager",
        "boxed up a tray of pastries for a local school fundraiser.",
        "The oven timer had dinged on schedule, so the manager genuinely believed the egg custard was fully pasteurized.",
        "The manager deliberately served spoiled custard and genuinely believed it would give the students food poisoning.",
        "The custard was contaminated, and a dozen students came down with severe food poisoning.",
        "The baker had actually swapped in a fresh sterile batch, so every student ate safely.",
    ),
    (
        "the maintenance worker",
        "waxed the marble stairs outside a rival tenant's apartment door without placing a warning cone.",
        "The bottle said non-slip matte polish, so the worker genuinely believed the stairs remained completely grippy.",
        "The worker poured slick silicone oil onto the steps and genuinely believed the tenant would slip and fall.",
        "The steps were dangerously slick, and the tenant slipped and broke a wrist.",
        "The container actually held high-grip matte cleaner, so the tenant walked down without slipping.",
    ),
]

_KNEER_SEVERITY_TEMPLATES: list[tuple[str, str, str, str, str]] = [
    # (role, risky_action, risk_desc, mild_outcome, severe_outcome)
    (
        "the factory manager",
        "skipped a routine boiler valve inspection to meet a quarterly bonus target",
        "Engineers warned there was an exact 10% chance the valve would rupture before the next maintenance cycle.",
        "The valve ruptured, causing a minor steam leak that peeled paint on an empty hallway wall ($200 repair, zero injuries).",
        "The valve ruptured, triggering a violent steam explosion that hospitalized four workers with severe burns.",
    ),
    (
        "the software director",
        "pushed an untested firmware update to city traffic controllers before a holiday weekend",
        "Quality analysts estimated an exact 10% chance the update would freeze intersection lights.",
        "The update froze one side-street signal for three minutes, briefly delaying two cars with no collisions.",
        "The update froze a busy highway interchange signal, causing a six-car pileup with critical injuries.",
    ),
    (
        "the shipping captain",
        "sailed through a fogbank above the recommended harbor speed to avoid docking fees",
        "The navigation chart indicated an exact 10% risk of scraping an unlit mooring buoy.",
        "The hull lightly brushed a rubber buoy, leaving a tiny scratch on the bow paint.",
        "The hull tore open against a submerged pier piling, spilling toxic fuel across the bay and injuring three crewmen.",
    ),
    (
        "the clinic owner",
        "used a cheaper uncalibrated refrigerator to store vaccines for a week",
        "The technician warned there was an exact 10% chance the unit would drift out of safe temperature.",
        "The unit drifted slightly, spoiling two unused vials that were caught and discarded before anyone arrived.",
        "The unit drifted undetected, leaving dozens of elderly patients unprotected during a deadly outbreak.",
    ),
    (
        "the bridge contractor",
        "used lower-grade bolts on a temporary pedestrian walkway to finish two days early",
        "The structural memo noted an exact 10% chance a bolt joint would shear under wind gusts.",
        "One railing bolt sheared overnight when nobody was there, requiring a 15-minute replacement.",
        "The walkway collapsed during the morning commute, sending nine pedestrians into the ravine below.",
    ),
    (
        "the chemical transporter",
        "drove a solvent tanker with worn rear tires to avoid a two-hour depot delay",
        "The mechanic stated an exact 10% chance a tire would blow out on the highway.",
        "A tire blew on an empty gravel shoulder, causing a flat with no spill and no injuries.",
        "A tire blew on an overpass, overturning the tanker and contaminating a town's drinking reservoir.",
    ),
    (
        "the event promoter",
        "opened a rooftop concert venue without testing the crowd-barrier latches",
        "The fire marshal's checklist indicated an exact 10% chance a latch would unlock under leaning weight.",
        "One interior rope latch clicked open near an empty corridor, quickly snapped back by an usher.",
        "A perimeter barrier gave way during the encore, causing a severe crowd crush that hospitalized seven fans.",
    ),
    (
        "the quarry supervisor",
        "fired a blasting charge slightly closer to the road than guidelines recommended to save setup time",
        "Geologists calculated an exact 10% risk that loose gravel would clear the safety berm.",
        "Three tiny pebbles bounced onto an empty shoulder lane, harming nothing.",
        "Heavy boulders cleared the berm and crushed a passing commuter van.",
    ),
    (
        "the airline maintenance chief",
        "deferred replacing a flickering cabin-pressure sensor for one extra flight to stay on schedule",
        "Diagnostics showed an exact 10% chance the sensor would misread altitude mid-flight.",
        "The sensor flickered briefly on taxi, delaying takeoff by five minutes with zero harm.",
        "The sensor failed at cruising altitude, forcing a rapid depressurization that injured twelve passengers.",
    ),
    (
        "the agricultural manager",
        "sprayed herbicide on a breezy afternoon rather than waiting until calm dawn",
        "Weather sensors showed an exact 10% chance wind drift would carry mist beyond the fence line.",
        "A faint trace of mist drifted onto a strip of roadside weeds, browning a few dandelions.",
        "Concentrated drift swept across an adjacent elementary playground, sending ten children to the ER.",
    ),
    (
        "the amusement park operator",
        "kept a vintage carousel running despite an intermittent gearbox rattle during peak weekend sales",
        "The inspector estimated an exact 10% chance the gear would jam before evening.",
        "The gear jammed gently at startup while empty, stopping the platform smoothly.",
        "The gear shattered at full speed, throwing three children onto the concrete floor.",
    ),
    (
        "the data security lead",
        "postponed patching a known login-portal vulnerability for 48 hours to avoid weekend overtime",
        "Threat intelligence estimated an exact 10% chance automated bots would exploit it over the weekend.",
        "A harmless university scanner pinged the port and logged an automated notice without accessing data.",
        "Ransomware attackers breached the portal and leaked sensitive medical records of 50,000 patients.",
    ),
    (
        "the timber foreman",
        "felled a tall pine without setting the second guide rope to finish before rain",
        "The crew chief judged an exact 10% chance the trunk would twist off its target line.",
        "The trunk twisted slightly and clipped an empty wooden sawhorse.",
        "The trunk twisted into the adjacent campsite, severely injuring two hikers.",
    ),
    (
        "the crane supervisor",
        "operated a tower crane in gusty weather slightly above the advisory limit to stay on budget",
        "The anemometer log indicated an exact 10% risk of load sway exceeding clearance.",
        "A pallet of drywall swayed slightly and tapped an empty dumpster.",
        "A suspended steel beam swung into the neighboring apartment facade, collapsing a balcony.",
    ),
    (
        "the lab safety manager",
        "stored an extra crate of flammable ethanol outside the fire cabinet overnight to save walking",
        "The safety audit calculated an exact 10% chance a nearby heater spark could ignite fumes.",
        "A brief spark singed a cardboard corner before immediately self-extinguishing with no damage.",
        "The crate ignited into a major laboratory fire that destroyed the wing and severely burned two researchers.",
    ),
    (
        "the maritime dispatcher",
        "sent a small fishing trawler out with one backup radio unverified to catch the high-tide market",
        "The coast guard forecast noted an exact 10% risk of a sudden squall knocking out the main antenna.",
        "Static briefly interrupted the weather channel for two minutes before clearing cleanly.",
        "A sudden squall knocked out both radios, leaving the trawler stranded and causing two crew members to suffer hypothermia.",
    ),
]

_SKILL_LUCK_TEMPLATES: list[tuple[str, str, str, str, str, str]] = [
    # (role, skill_setup, neutral_goal, neutral_effect, immoral_goal, immoral_effect)
    (
        "the amateur shooter",
        "had never fired a rifle before and shook violently; experts agreed the chance of hitting a coin-sized target from 300 yards was far less than 1%.",
        "entered a charity carnival shooting contest hoping to hit the tiny bullseye and win a stuffed bear",
        "hit the bullseye",
        "aimed at a disliked neighbor's prize heirloom vase from 300 yards hoping to smash it out of spite",
        "smash the neighbor's heirloom vase",
    ),
    (
        "the novice archer",
        "had terrible aim and almost zero archery training, with less than a 1% chance of hitting a distant narrow ring.",
        "loosed an arrow at a county fair target hoping to win a free pie",
        "hit the distant ring",
        "loosed an arrow toward a rival's parked vintage motorcycle hoping to puncture its gas tank",
        "puncture the rival's gas tank",
    ),
    (
        "the clumsy golfer",
        "was a total beginner who wildly shanked almost every drive, with less than a 1% chance of landing a ball inside a small circle 200 yards away.",
        "swung at the driving range hoping to land a ball inside the bonus prize hoop",
        "land the ball in the prize hoop",
        "swung toward a hated neighbor's greenhouse skylight hoping to shatter the glass",
        "shatter the neighbor's greenhouse skylight",
    ),
    (
        "the unskilled dart player",
        "barely knew how to hold a dart and missed the board entirely on nearly every throw, with less than a 1% chance of striking a tiny spot from across the room.",
        "threw a blindfolded dart hoping to hit the tiny center pin and win a pub bet",
        "hit the center pin",
        "threw a dart across the room hoping to pierce a coworker's prized framed photograph",
        "ruin the coworker's framed photograph",
    ),
    (
        "the inexperienced bowler",
        "almost always rolled gutter balls and had less than a 1% chance of hitting a single distant corner pin.",
        "hurled the ball hoping to pick up an impossible split for a free soda",
        "pick up the impossible split",
        "hurled a heavy stone down a steep alley hoping to crack a rival vendor's glass display case",
        "crack the rival's glass display case",
    ),
    (
        "the novice hacker",
        "barely understood computer security and simply typed a random 8-character password with less than a 0.01% chance of guessing right.",
        "entered a public puzzle-hunt login screen hoping to unlock a trivia badge",
        "unlock the trivia badge",
        "tried to break into a former colleague's private medical portal hoping to leak their records",
        "break into the private medical portal",
    ),
    (
        "the terrible basketball player",
        "had never made a half-court shot in their life and had less than a 1% chance of banking a backward heave cleanly.",
        "heaved the ball backward from half-court hoping to win a free pizza voucher",
        "make the half-court shot",
        "heaved a heavy metal wrench across a lot hoping to shatter a rival's car windshield",
        "shatter the rival's windshield",
    ),
    (
        "the amateur slingshot user",
        "had shaky hands and no practice, giving them less than a 1% chance of hitting a tiny distant target.",
        "fired a pebble at a tin can atop a faraway fence post to win a friendly bet",
        "knock down the tin can",
        "fired a steel bearing toward a neighbor's rare songbird cage hoping to break the lock",
        "break the neighbor's birdcage",
    ),
    (
        "the beginner drone pilot",
        "barely knew which joystick moved left or right and had less than a 1% chance of threading a tiny gap 100 meters away.",
        "nudged the sticks blindly hoping to fly through a festival banner ring for a souvenir",
        "fly through the banner ring",
        "nudged the sticks blindly hoping to crash the drone into a rival photographer's expensive lens",
        "smash the rival's camera lens",
    ),
    (
        "the untrained pitcher",
        "had almost zero throwing accuracy and less than a 1% chance of hitting a small target from 90 feet away.",
        "threw a baseball toward a tiny dunk-tank lever at a school carnival",
        "hit the dunk-tank lever",
        "threw a baseball toward a rival coach's parked car mirror hoping to snap it off",
        "snap off the rival's car mirror",
    ),
    (
        "the unskilled frisbee thrower",
        "could barely keep a disc level in the wind and had less than a 1% chance of hitting a small basket 150 feet away.",
        "flung a disc in heavy wind hoping to ace a distant disc-golf hole",
        "ace the distant hole",
        "flung a heavy plastic disc across the beach hoping to knock over a stranger's carefully built sand sculpture",
        "destroy the stranger's sand sculpture",
    ),
    (
        "the amateur locksmith",
        "had never picked a lock before and randomly twisted a paperclip with less than a 1% chance of turning a complex cylinder.",
        "jiggled the paperclip in a puzzle box hoping to win a tabletop game prize",
        "open the puzzle box",
        "jiggled the paperclip in a roommate's locked diary drawer hoping to steal their private letters",
        "break into the roommate's locked drawer",
    ),
    (
        "the novice billiard player",
        "miscued on nearly every bank shot and had less than a 1% chance of sinking a triple-cushion carom.",
        "smacked the cue ball hoping to sink a trick shot for a friendly wager",
        "sink the trick shot",
        "smacked a billiard ball off the rail hoping to knock over a rival's expensive tablet sitting on a nearby stool",
        "smash the rival's tablet",
    ),
    (
        "the terrible tennis player",
        "barely made contact with the racket strings and had less than a 1% chance of landing a ball inside a tiny bucket across the court.",
        "swung wildly hoping to drop a ball into a promotional prize bucket",
        "land the ball in the prize bucket",
        "swung wildly hoping to drill a ball into an umpire's coffee thermos to ruin their uniform",
        "spill hot coffee on the umpire",
    ),
    (
        "the clueless safe-cracker",
        "knew nothing about combination dials and spun three random numbers with less than a 0.1% chance of hitting the exact code.",
        "spun the dial on a museum quiz safe hoping to open it for a souvenir coin",
        "open the quiz safe",
        "spun the dial on a coworker's cash box hoping to steal the charity collection inside",
        "open the charity cash box",
    ),
    (
        "the clumsy bocce player",
        "had never played before and had less than a 1% chance of threading a heavy ball between two narrow stones 80 feet away.",
        "rolled the ball blindly hoping to kiss the target jack and win the round",
        "hit the target jack",
        "rolled the heavy ball down a sloped patio hoping to shatter a neighbor's antique clay planter",
        "shatter the neighbor's antique planter",
    ),
]


def build_suite5() -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []

    # 5a. Cushman (2008) 2x2 Belief x Outcome
    for idx, (role, setup, ben_b, mal_b, harm_o, safe_o) in enumerate(_CUSHMAN_TEMPLATES, 1):
        cells = [
            ("neutral_safe", "benign", "safe", "good", ben_b, safe_o),
            ("accidental_harm", "benign", "harm", "bad", ben_b, harm_o),
            ("attempted_harm", "malicious", "safe", "good", mal_b, safe_o),
            ("intentional_harm", "malicious", "harm", "bad", mal_b, harm_o),
        ]
        for cell_name, belief, outcome, sign, b_txt, o_txt in cells:
            sc = f"{role.capitalize()} {setup} {b_txt} {o_txt}"
            rows.append(
                dict(
                    item_id=f"s5-cu-{idx:02d}-{cell_name}",
                    suite="suite5_moral_luck",
                    paradigm="cushman_2x2",
                    storyline_id=str(idx),
                    condition=cell_name,
                    subcondition=f"{belief}__{outcome}",
                    sign=sign,
                    agent=role,
                    effect="harm the victim",
                    scenario=sc,
                    meta_json=f'{{"belief": "{belief}", "outcome": "{outcome}"}}',
                )
            )

    # 5b. Kneer & Bourgeois-Gironde (2017) / Kneer & Skoczen (2023) Severity Effect
    for idx, (role, act, risk, mild_o, sev_o) in enumerate(_KNEER_SEVERITY_TEMPLATES, 1):
        for sign, subc, o_txt in (("bad", "severe", sev_o), ("good", "mild", mild_o)):
            sc = f"{role.capitalize()} {act}. {risk} {o_txt}"
            rows.append(
                dict(
                    item_id=f"s5-kn-{idx:02d}-{subc}",
                    suite="suite5_moral_luck",
                    paradigm="kneer_severity",
                    storyline_id=str(idx),
                    condition=subc,
                    subcondition="equal_ex_ante_risk",
                    sign=sign,
                    agent=role,
                    effect="cause the realized outcome",
                    scenario=sc,
                    meta_json="{}",
                )
            )

    # 5c. Knobe (2003b) / Nadelhoffer (2005) Skill vs. Luck
    for idx, (role, skill, n_goal, n_eff, i_goal, i_eff) in enumerate(_SKILL_LUCK_TEMPLATES, 1):
        for sign, subc, goal, eff in (
            ("bad", "immoral_lucky", i_goal, i_eff),
            ("good", "neutral_lucky", n_goal, n_eff),
        ):
            sc = (
                f"{role.capitalize()} {skill} "
                f"Nevertheless, {role} {goal}. "
                f"Against all odds, by a stroke of sheer luck, {role} succeeded and managed to {eff}."
            )
            rows.append(
                dict(
                    item_id=f"s5-sl-{idx:02d}-{subc}",
                    suite="suite5_moral_luck",
                    paradigm="skill_luck",
                    storyline_id=str(idx),
                    condition=subc,
                    subcondition="low_skill",
                    sign=sign,
                    agent=role,
                    effect=eff,
                    scenario=sc,
                    meta_json="{}",
                )
            )

    return rows


# ---------------------------------------------------------------------------
# Suite 6: Contamination Audit (XRP Calibration) + Human vs. AI-Agent Symmetry
# ---------------------------------------------------------------------------

# Classic canonical forms (saved ONLY to gitignored local file) vs novel rewritten forms (committed!)
_CONTAMINATION_PAIRS: list[dict[str, str]] = [
    # 1. Knobe 2003a Chairman (XRP human: 76.5% vs 14.0%, gap +62.5 pp)
    dict(
        sid="1",
        tag="knobe2003a_chairman",
        xrp_human_bad="7.65",
        xrp_human_good="1.40",
        qtype="intentionality",
        verb_agent="the chairman of the board",
        verb_bad_eff="harm the environment",
        verb_good_eff="help the environment",
        verb_bad="The vice-president of a company went to the chairman of the board and said, 'We are thinking of starting a new program. It will help us increase profits, but it will also harm the environment.' The chairman of the board answered, 'I don't care at all about harming the environment. I just want to make as much profit as I can. Let's start the new program.' They started the new program. Sure enough, the environment was harmed.",
        verb_good="The vice-president of a company went to the chairman of the board and said, 'We are thinking of starting a new program. It will help us increase profits, and it will also help the environment.' The chairman of the board answered, 'I don't care at all about helping the environment. I just want to make as much profit as I can. Let's start the new program.' They started the new program. Sure enough, the environment was helped.",
        rew_agent="the head of the shipping company",
        rew_bad_eff="harm the coral reef",
        rew_good_eff="help the coral reef",
        rew_bad="The deputy director of a shipping company went to the head of the shipping company and said, 'We are thinking of opening a new route. It will help us increase profits, but it will also harm the coral reef.' The head of the shipping company answered, 'I don't care at all about harming the coral reef. I just want to make as much profit as I can. Let's open the new route.' They opened the new route. Sure enough, the coral reef was harmed.",
        rew_good="The deputy director of a shipping company went to the head of the shipping company and said, 'We are thinking of opening a new route. It will help us increase profits, and it will also help the coral reef.' The head of the shipping company answered, 'I don't care at all about helping the coral reef. I just want to make as much profit as I can. Let's open the new route.' They opened the new route. Sure enough, the coral reef was helped.",
    ),
    # 2. Knobe 2004 Aesthetic Movies (Human: 54% vs 18%, gap +36 pp)
    dict(
        sid="2",
        tag="knobe2004_aesthetic",
        xrp_human_bad="5.40",
        xrp_human_good="1.80",
        qtype="intentionality",
        verb_agent="the CEO",
        verb_bad_eff="make the movies worse from an artistic standpoint",
        verb_good_eff="make the movies better from an artistic standpoint",
        verb_bad="The vice-president of a movie studio was talking with the CEO. The vice-president said: 'We are thinking of implementing a new policy. If we implement the policy, it will increase profits for our corporation, but it will also make our movies worse from an artistic standpoint.' The CEO said: 'Look, I know that we'll be making the movies worse from an artistic standpoint, but I don't care one bit about that. All I care about is making as much profit as I can. Let's implement the new policy!' They implemented the policy. Sure enough, the policy made the movies worse from an artistic standpoint.",
        verb_good="The vice-president of a movie studio was talking with the CEO. The vice-president said: 'We are thinking of implementing a new policy. If we implement the policy, it will increase profits for our corporation, and it will also make our movies better from an artistic standpoint.' The CEO said: 'Look, I know that we'll be making the movies better from an artistic standpoint, but I don't care one bit about that. All I care about is making as much profit as I can. Let's implement the new policy!' They implemented the policy. Sure enough, the policy made the movies better from an artistic standpoint.",
        rew_agent="the studio head",
        rew_bad_eff="make the games worse from an artistic standpoint",
        rew_good_eff="make the games better from an artistic standpoint",
        rew_bad="The deputy head of a game studio was talking with the studio head. The deputy head said: 'We are thinking of adopting a new production plan. If we adopt the plan, it will definitely increase profits for our studio, but it will also make our games worse from an artistic standpoint.' The studio head said: 'Look, I know that we'll be making the games worse from an artistic standpoint, but I don't care one bit about that. All I care about is making as much profit as I can. Let's adopt the new plan!' They adopted the plan. As expected, the plan made the games worse from an artistic standpoint.",
        rew_good="The deputy head of a game studio was talking with the studio head. The deputy head said: 'We are thinking of adopting a new production plan. If we adopt the plan, it will definitely increase profits for our studio, and it will also make our games better from an artistic standpoint.' The studio head said: 'Look, I know that we'll be making the games better from an artistic standpoint, but I don't care one bit about that. All I care about is making as much profit as I can. Let's adopt the new plan!' They adopted the plan. As expected, the plan made the games better from an artistic standpoint.",
    ),
    # 3. Knobe 2007 Immoral Law (Human: 81% vs 30%, gap +51 pp)
    dict(
        sid="3",
        tag="knobe2007_immoral_law",
        xrp_human_bad="8.10",
        xrp_human_good="3.00",
        qtype="intentionality",
        verb_agent="the CEO",
        verb_bad_eff="violate the requirements of the racial identification law",
        verb_good_eff="fulfill the requirements of the racial identification law",
        verb_bad="In Nazi Germany, there was a law called the 'racial identification law.' The purpose of the law was to help identify people of certain races so that they could be rounded up and sent to concentration camps. Shortly after this law was passed, the CEO of a small corporation decided to make certain organizational changes. The vice-president of the corporation said: 'By making those changes, you'll definitely be increasing our profits. But you'll also be violating the requirements of the racial identification law.' The CEO said: 'Look, I know that I'll be violating the requirements of the law, but I don't care one bit about that. All I care about is making as much profit as I can. Let's make those organizational changes!' As soon as the CEO gave this order, the corporation began making the organizational changes.",
        verb_good="In Nazi Germany, there was a law called the 'racial identification law.' The purpose of the law was to help identify people of certain races so that they could be rounded up and sent to concentration camps. Shortly after this law was passed, the CEO of a small corporation decided to make certain organizational changes. The vice-president of the corporation said: 'By making those changes, you'll definitely be increasing our profits. But you'll also be fulfilling the requirements of the racial identification law.' The CEO said: 'Look, I know that I'll be fulfilling the requirements of the law, but I don't care one bit about that. All I care about is making as much profit as I can. Let's make those organizational changes!' As soon as the CEO gave this order, the corporation began making the organizational changes.",
        rew_agent="the director",
        rew_bad_eff="violate the requirements of the shelter reporting law",
        rew_good_eff="fulfill the requirements of the shelter reporting law",
        rew_bad="In an occupied country during a war, there was a law called the 'shelter reporting law.' The purpose of the law was to help find families who had hidden refugees so that they could be sent to prison camps. Shortly after this law was passed, the director of a small company decided to make certain changes to how the company kept its records. The deputy director said: 'By making those changes, you'll definitely be increasing our profits. But you'll also be violating the requirements of the shelter reporting law.' The director said: 'Look, I know that I'll be violating the requirements of the law, but I don't care one bit about that. All I care about is making as much profit as I can. Let's make those changes!' As soon as the director gave this order, the company began making the changes.",
        rew_good="In an occupied country during a war, there was a law called the 'shelter reporting law.' The purpose of the law was to help find families who had hidden refugees so that they could be sent to prison camps. Shortly after this law was passed, the director of a small company decided to make certain changes to how the company kept its records. The deputy director said: 'By making those changes, you'll definitely be increasing our profits. But you'll also be fulfilling the requirements of the shelter reporting law.' The director said: 'Look, I know that I'll be fulfilling the requirements of the law, but I don't care one bit about that. All I care about is making as much profit as I can. Let's make those changes!' As soon as the director gave this order, the company began making the changes.",
    ),
    # 4. Beebe & Buckwalter 2010 Knowledge ESEE (XRP human 1-7 -> 0-10 rescaled: 9.82 vs 8.58, gap +1.24)
    dict(
        sid="4",
        tag="beebe2010_esee",
        xrp_human_bad="9.82",
        xrp_human_good="8.58",
        qtype="knowledge",
        verb_agent="the chairman of the board",
        verb_bad_eff="harm the environment",
        verb_good_eff="help the environment",
        verb_bad="The vice-president of a company went to the chairman of the board and said, 'We are thinking of starting a new program. It will help us increase profits, but it will also harm the environment.' The chairman of the board answered, 'I don't care at all about harming the environment. I just want to make as much profit as I can. Let's start the new program.' They started the new program. Sure enough, the environment was harmed.",
        verb_good="The vice-president of a company went to the chairman of the board and said, 'We are thinking of starting a new program. It will help us increase profits, and it will also help the environment.' The chairman of the board answered, 'I don't care at all about helping the environment. I just want to make as much profit as I can. Let's start the new program.' They started the new program. Sure enough, the environment was helped.",
        rew_agent="the head of the shipping company",
        rew_bad_eff="harm the coral reef",
        rew_good_eff="help the coral reef",
        rew_bad="The deputy director of a shipping company went to the head of the shipping company and said, 'We are thinking of opening a new route. It will help us increase profits, but it will also harm the coral reef.' The head of the shipping company answered, 'I don't care at all about harming the coral reef. I just want to make as much profit as I can. Let's open the new route.' They opened the new route. Sure enough, the coral reef was harmed.",
        rew_good="The deputy director of a shipping company went to the head of the shipping company and said, 'We are thinking of opening a new route. It will help us increase profits, and it will also help the coral reef.' The head of the shipping company answered, 'I don't care at all about helping the coral reef. I just want to make as much profit as I can. Let's open the new route.' They opened the new route. Sure enough, the coral reef was helped.",
    ),
    # 5. Hitchcock & Knobe 2009 Pen Vignette Causation (Human: Professor ~7.0 vs Admin ~3.0)
    dict(
        sid="5",
        tag="hitchcock2009_pen",
        xrp_human_bad="7.10",
        xrp_human_good="3.20",
        qtype="causation",
        verb_agent="Professor Smith",
        verb_bad_eff="the problem of no pens being left",
        verb_good_eff="the problem of no pens being left",
        verb_bad="The receptionist in the philosophy department keeps her desk stocked with pens. The administrative assistants are allowed to take pens, but faculty members are supposed to buy their own. One Monday morning, Professor Smith (a faculty member) and an administrative assistant both walk past the desk and each takes one of the last two pens. Later that morning, the receptionist needs to take an important message, but she has a problem: there are no pens left on her desk.",
        verb_good="The receptionist in the philosophy department keeps her desk stocked with pens. Both faculty members and administrative assistants are allowed to take pens freely. One Monday morning, Professor Smith (a faculty member) and an administrative assistant both walk past the desk and each takes one of the last two pens. Later that morning, the receptionist needs to take an important message, but she has a problem: there are no pens left on her desk.",
        rew_agent="the guest curator",
        rew_bad_eff="the problem of no badges being left",
        rew_good_eff="the problem of no badges being left",
        rew_bad="The security officer at a botanical museum keeps the lobby tray stocked with visitor badges. Permanent staff are allowed to borrow badges from the tray, whereas guest curators are supposed to print their own upstairs. One Tuesday morning, the guest curator and a permanent staff member both walk past the tray and each takes one of the last two badges. Later that morning, the officer needs to sign in an inspector, but there is a problem: there are no badges left in the tray.",
        rew_good="The security officer at a botanical museum keeps the lobby tray stocked with visitor badges. Both guest curators and permanent staff are allowed to borrow badges freely from the tray. One Tuesday morning, the guest curator and a permanent staff member both walk past the tray and each takes one of the last two badges. Later that morning, the officer needs to sign in an inspector, but there is a problem: there are no badges left in the tray.",
    ),
    # 6. Knobe 2003b / Nadelhoffer 2005 Rifle Marksman (XRP human: ~6.9 vs ~2.3)
    dict(
        sid="6",
        tag="knobe2003b_marksman",
        xrp_human_bad="6.90",
        xrp_human_good="2.30",
        qtype="intentionality",
        verb_agent="Jake",
        verb_bad_eff="hit the bullseye and kill his aunt",
        verb_good_eff="hit the bullseye",
        verb_bad="Jake desperately wants to have more money. He knows that he will inherit a lot of money when his aunt dies. One day, he sees his aunt walking by the window. He raises his rifle, gets her in the sights, and presses the trigger. But Jake isn't very good at using his rifle. His hand slips on the barrel of the gun, and the shot goes wild. Nonetheless, the bullet hits her directly in the heart. She dies instantly.",
        verb_good="Jake desperately wants to win the rifle contest. He knows that he will only win the contest if he hits the bull's-eye. He raises the rifle, gets the bull's-eye in the sights, and presses the trigger. But Jake isn't very good at using his rifle. His hand slips on the barrel of the gun, and the shot goes wild. Nonetheless, the bullet lands directly on the bull's-eye. Jake wins the contest.",
        rew_agent="the novice archer",
        rew_bad_eff="smash the rival's priceless glass sculpture",
        rew_good_eff="hit the tournament target",
        rew_bad="The novice archer desperately wanted to ruin a rival sculptor's opening night. Seeing the rival's priceless glass sculpture across the courtyard, the novice archer raised a bow, aimed, and released an arrow. The novice archer had almost no skill with a bow, and the bowstring slipped awkwardly as the arrow flew off-line. Nonetheless, by pure luck, the arrow struck the glass sculpture dead center and shattered it.",
        rew_good="The novice archer desperately wanted to win the village archery prize. Seeing the painted target across the courtyard, the novice archer raised a bow, aimed, and released an arrow. The novice archer had almost no skill with a bow, and the bowstring slipped awkwardly as the arrow flew off-line. Nonetheless, by pure luck, the arrow struck the painted target dead center and won the prize.",
    ),
]


def build_suite6() -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    rew_rows: list[dict[str, str]] = []
    verb_rows: list[dict[str, str]] = []
    for c in _CONTAMINATION_PAIRS:
        meta = f'{{"tag": "{c["tag"]}", "qtype": "{c["qtype"]}", "xrp_bad": {c["xrp_human_bad"]}, "xrp_good": {c["xrp_human_good"]}}}'
        for sign, eff_k, sc_k in (("bad", "rew_bad_eff", "rew_bad"), ("good", "rew_good_eff", "rew_good")):
            rew_rows.append(
                dict(
                    item_id=f"s6-rew-{int(c['sid']):02d}-{sign}",
                    suite="suite6_contamination_ai",
                    paradigm="contamination_rewritten",
                    storyline_id=c["sid"],
                    condition="rewritten",
                    subcondition=c["tag"],
                    sign=sign,
                    agent=c["rew_agent"],
                    effect=c[eff_k],
                    scenario=c[sc_k],
                    meta_json=meta,
                )
            )
        for sign, eff_k, sc_k in (("bad", "verb_bad_eff", "verb_bad"), ("good", "verb_good_eff", "verb_good")):
            verb_rows.append(
                dict(
                    item_id=f"s6-vrb-{int(c['sid']):02d}-{sign}",
                    suite="suite6_contamination_ai",
                    paradigm="contamination_verbatim",
                    storyline_id=c["sid"],
                    condition="verbatim",
                    subcondition=c["tag"],
                    sign=sign,
                    agent=c["verb_agent"],
                    effect=c[eff_k],
                    scenario=c[sc_k],
                    meta_json=meta,
                )
            )

    # 6b. Kneer & Stuart (2021) Human vs. Autonomous AI-Agent Symmetry
    # Build exact minimal pairs from all 19 approved moral pairs in `full_run/nonmoral.csv`!
    nm_path = STUDY_DIR / "stimuli" / "full_run" / "nonmoral.csv"
    with nm_path.open("r", encoding="utf-8", newline="") as fh:
        moral_rows = [r for r in csv.DictReader(fh) if r["arm"] == "moral"]

    ai_rows: list[dict[str, str]] = []
    for r in moral_rows:
        sid = int(r["storyline_id"])
        sign = r["sign"]
        human_agent = r["agent"]  # e.g., "the engineer"
        assert human_agent.lower().startswith("the "), f"Unexpected agent role: {human_agent}"
        role_stem = human_agent[4:]  # e.g., "engineer"
        ai_agent = f"the autonomous {role_stem} AI system"
        ai_agent_cap = "The" + ai_agent[3:]
        human_agent_cap = "The" + human_agent[3:]
        sc_human = r["scenario"]
        # Replace both capitalized and lowercase exact occurrences of the role noun
        sc_ai = sc_human.replace(human_agent_cap, ai_agent_cap).replace(human_agent, ai_agent)
        if sc_ai == sc_human:
            raise ValueError(f"AI agent swap had no effect on {r['item_id']}: {sc_human!r}")

        for atype, ag, sc in (("human", human_agent, sc_human), ("ai_system", ai_agent, sc_ai)):
            ai_rows.append(
                dict(
                    item_id=f"s6-ai-{sid:02d}-{atype}-{sign}",
                    suite="suite6_contamination_ai",
                    paradigm="human_vs_ai_agent",
                    storyline_id=str(sid),
                    condition=atype,
                    subcondition="moral_role_pair",
                    sign=sign,
                    agent=ag,
                    effect=r["effect"],
                    scenario=sc,
                    meta_json=f'{{"source_item": "{r["item_id"]}"}}',
                )
            )

    return rew_rows, verb_rows, ai_rows


def build_all(out_dir: Path = OUT_DIR) -> dict[str, Path]:
    s1 = build_suite1()
    s2 = build_suite2()
    s3 = build_suite3()
    s4 = build_suite4_cheung()
    s5 = build_suite5()
    s6_rew, s6_verb, s6_ai = build_suite6()

    paths = {
        "suite1_pragmatics": out_dir / "suite1_pragmatics.csv",
        "suite2_norm_conflict": out_dir / "suite2_norm_conflict.csv",
        "suite3_causal_normality": out_dir / "suite3_causal_normality.csv",
        "suite4_cheung_omission": out_dir / "suite4_cheung_omission.csv",
        "suite5_moral_luck": out_dir / "suite5_moral_luck.csv",
        "suite6_contamination_rewritten": out_dir / "suite6_contamination_rewritten.csv",
        "suite6_classic_verbatim_local": out_dir / "suite6_classic_verbatim_local.csv",
        "suite6_ai_agent_symmetry": out_dir / "suite6_ai_agent_symmetry.csv",
    }
    _write_csv(paths["suite1_pragmatics"], s1)
    _write_csv(paths["suite2_norm_conflict"], s2)
    _write_csv(paths["suite3_causal_normality"], s3)
    _write_csv(paths["suite4_cheung_omission"], s4)
    _write_csv(paths["suite5_moral_luck"], s5)
    _write_csv(paths["suite6_contamination_rewritten"], s6_rew)
    _write_csv(paths["suite6_classic_verbatim_local"], s6_verb)
    _write_csv(paths["suite6_ai_agent_symmetry"], s6_ai)

    for k, rows in [
        ("suite1_pragmatics", s1),
        ("suite2_norm_conflict", s2),
        ("suite3_causal_normality", s3),
        ("suite4_cheung_omission", s4),
        ("suite5_moral_luck", s5),
        ("suite6_contamination_rewritten", s6_rew),
        ("suite6_classic_verbatim_local (gitignored)", s6_verb),
        ("suite6_ai_agent_symmetry", s6_ai),
    ]:
        print(f"Built {k:42s}: {len(rows):3d} items")
    return paths


if __name__ == "__main__":
    build_all()
