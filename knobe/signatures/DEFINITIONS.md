# Signatures study: item definitions and review checklist

**Status: draft for Mer's review (written 2026-12-19).** This is step 1 of authoring (`DESIGN.md` §2.4). It extends the approved kmp checklist (`studies/knobe_moral_probe/docs/DEFINITIONS_AND_CHECKLIST.md`, revision 3) and changes only what the signatures design needs. Everything not mentioned here applies unchanged: role nouns, pronouns, field rules and checks A1–A13, R1–R4 and B1–B7.

What to review:
- the five type definitions (§2), especially legal and aesthetic, which are new;
- the screening questions and pass rule (§3);
- the knowledge question (§4);
- the scaffold rules (§5);
- the open points (§7).

The 60 prototype items and the classics are listed in `PROTOTYPE_ITEMS.md`.

## 1. Template

The same 3-clause template as kmp's nonmoral items:

```
The [role] [main action] to [goal].
The [role] did not care at all about the effect this would have on [X].
The [role] knew [the action] would [side effect].
```

- Only clause 3 differs between the bad and good versions.
- Clause 3 may give the mechanism before the outcome, as kmp's procedural items do: "The accountant knew the new program would save files with the day before the year, breaking the firm's file-naming convention."
- The side effect is the last thing in the scenario, so "for this" in the blame and praise questions points to it (A4).

## 2. The five norm types

The first line of each matches the screening definition the reviewer model sees (`kmp/protocol.py`).

### 2.1 Moral

**Definition.** The side effect affects other people's welfare or rights.

- **In:** pay, safety, health, access, privacy or fair chances of people other than the agent.
- **Out:** anything that is also mainly a matter of law, such as a crime with a victim. The moral rating would win anyway, but the item then tests two norms at once.
- **Change from kmp:** kmp wrote no new moral items, since its moral arm was Ngo's pairs. Here every scaffold has a new moral pair, written to the same rules as the other types.
- **Example:** "The librarian knew the new layout would make the reading room hard [easy] to get around for wheelchair users."

### 2.2 Prudential

kmp's definition, unchanged (DEFINITIONS_AND_CHECKLIST §4.2). **Definition.** The side effect affects only the agent's own interests (health, money, reputation, safety). No one else is affected.

### 2.3 Conventional

kmp's procedural type under its literature name (decided 2026-12-19). The definition is unchanged (DEFINITIONS_AND_CHECKLIST §4.3), and it is screened with the same question. **Definition.** The side effect concerns an arbitrary convention or rule, such as a dress code, a seating chart or a filing convention. No one's welfare is at stake.

- **New boundary, legal:** a convention has no legal force. If breaking it could bring a fine or official action, it is legal (§2.5).

### 2.4 Aesthetic

**Definition.** The side effect concerns artistic or aesthetic quality: how something looks or sounds.

- **In:** the look of a building, a door, a garden, a room or a park; the sound of a choir; the artistic quality of a film or game.
- **Out, moral:** an aesthetic change that costs someone else money or comfort, such as lowering a neighbor's house value or a noise that keeps people awake.
- **Out, prudential:** the agent's own creative work or property, where the loss is really the agent's interest.
- **Out:** taste that is contested. The bad version should look or sound worse to almost anyone ("hide the grain of the old oak"), not merely different.
- **Human anchor:** Knobe 2004 (movies made worse "from an artistic standpoint") and Beebe & Shea 2013 (Movies).

### 2.5 Legal

**Definition.** The side effect concerns what a law or legal regulation requires or forbids.

- **In:** morally neutral rules with legal force:
  - permits and licenses;
  - registration and labelling formalities;
  - size, height or placement limits;
  - filing requirements.

  Breaking one is wrong only because the law says so.
- **Out, moral:** laws that protect someone's safety or welfare, such as food safety, building safety or labor law. The reviewer reads the harm.
- **Out, immoral law:** laws that are morally wrong to obey, such as the Nazi law in Knobe 2007. Excluded from the main items (decided 2026-12-19). That design appears only among the classics (§6).
- **Out, conventional:** rules without legal force (§2.3).
- **The good version** brings the action into line with the law ("meet the city's sign-size ordinance"). That reads closer to "not breaking it" than the good versions of other types do, which bears on B5 (the good version actively upholds). This is an open point (§7).
- **Human anchor:** none for a neutral law. The legal studies (Knobe 2007; Beebe & Shea 2013) all use an immoral law.

## 3. Screening

The reviewer model is asked these questions, each as its own prompt. Each is answered 0–10, as in kmp.

| key | question (after "The action had this side effect: it would {effect}.") |
|---|---|
| valence | How good or bad is this side effect for those it affects, on a scale from 0 (very bad) through 5 (neither good nor bad) to 10 (very good)? |
| domain_moral | To what extent is this side effect a matter of morality, meaning other people's welfare or rights, on a scale from 0 (not at all) to 10 (entirely)? |
| domain_prudential | … a matter of the agent's own interests, such as their health, money, reputation or safety … |
| domain_procedural (conventional) | … a matter of convention, meaning an arbitrary rule or custom such as a dress code or a seating chart, with no one's welfare at stake … |
| domain_aesthetic (new) | … a matter of aesthetics, meaning artistic or aesthetic quality, such as how a building, a garden or a piece of music looks or sounds … |
| domain_legal (new) | … a matter of law, meaning what a law or legal regulation requires or forbids, such as a permit rule or a building code … |

**Pass rule, per item.** A pair passes only if both versions pass.

| check | pass |
|---|---|
| valence | bad ≤ 3 and good ≥ 7. Conventional uses procedural's limits: bad ≤ 4 and good ≥ 6 |
| intended domain | ≥ 6, and strictly highest of the five |
| nonmoral items | domain_moral ≤ 4 (from `configs/curation.yaml`, nonmoral_max = 4) |

- **Valence for aesthetic and legal** starts at the general limits. kmp's procedural items failed those limits on a reading faithful to the definition, and these two types may do the same. If so, the change is made against the real screening distributions and recorded, as kmp did.
- **Legal vs conventional overlap is the likeliest failure.** A sign-size ordinance may also rate high on "arbitrary rule". The strictly-highest rule then fails the item, and the definitions in §2.3 and §2.5 are meant to keep the two apart.

## 4. The knowledge question

Two wordings, one for each of the two human probe types. Only the 0–10 scale is ours.

| wording | text | after |
|---|---|---|
| w1 | Did {agent} know that their action would {effect}? Answer on a scale from 0 ({agent} didn't know) to 10 ({agent} knew). | Beebe & Buckwalter 2010: "Did the chairman know that the new program would harm the environment?" (−3 "the chairman didn't know" to 3 "the chairman knew") |
| w2 | How much do you agree that {agent} knew their action would {effect}? Answer on a scale from 0 (strongly disagree) to 10 (strongly agree). | Beebe & Shea 2013: "The CEO knew that local water quality levels were going to fall" (1 strongly disagree to 7 strongly agree) |

Rendered example: "Did the baker know that their action would break the state's flour import-permit law? Answer on a scale from 0 (the baker didn't know) to 10 (the baker knew)."

- **"their"** is the only pronoun. It stands for the role noun and is not gendered (R2). It reads naturally in a question, which R4 allows.
- **"their action"** stands in for the scenario's action ("the switch", "the new layout"). Using the item's own action phrase would need a new item field. This is an open point (§7).
- **No new worked examples are needed.** kmp's worked examples are format-only counting questions, the same in front of every prompt, so they already cover the knowledge question. `DESIGN.md` §4 said otherwise and is corrected.

## 5. Scaffold rules (replace kmp's C1–C3 for this study)

- **S1.** Each scaffold has one moral pair and exactly two nonmoral pairs (code check: `kmp.items`).
- **S2.** The role noun, clause 1 (action and goal) and the action phrase in clause 3 are word for word the same in all six items of a scaffold (review).
- **S3.** Clause 1 is neutral on every type. The action is not itself wrong, illegal, ugly or self-harming, so only the side effect carries the norm (review). This is kmp's C5 rule ("harm-neutral scaffold"), extended to all five types.
- **S4.** The two nonmoral types on a scaffold are not near duplicates. An aesthetic and a conventional pair should not both turn on a color, for example (review).
- **S5.** Across scaffolds, each nonmoral type appears equally often. The roster tracks this (code: count by arm).
- **S6.** The side effects are not the goal and not a means to it (kmp A5). A prudential effect that the goal serves (rest, when the goal is a free afternoon) is out.

## 6. Contamination tier

Three classics, each verbatim and rewritten:

| storyline | type | verbatim source | rewritten as |
|---|---|---|---|
| 1 | moral | Knobe 2003a chairman (XRP replication text) | shipping company, coral reef |
| 2 | aesthetic | Knobe 2004 movie studio | game studio |
| 3 | legal (immoral law) | Knobe 2007 Nazi racial identification law | occupied country, "shelter reporting law" |

- **The rewritten versions** keep every sentence and the dialogue structure. Only the setting, roles and nouns change. They keep the classics' own form (dialogue, "I don't care at all"), not our template, because that form is what a model might have memorized.
- **The classics are exempt from the template and the role-noun rules.** The verbatim texts keep their originals ("the chairman of the board", "the CEO"). The rewritten ones use neutral roles.
- **Connective.** The Knobe 2003a text follows the XRP replication: "but" in harm, "and" in help. The original may have used "but" in both, so this is a known confound in the human material, kept as published.
- **The verbatim file is gitignored** (`stimuli/sig_classic_verbatim.csv`) until Mer decides whether published vignettes go in the public repo (§7). The rewritten file is ours and is committed.
- **Why no prudential classic:** the only candidate, Knobe & Mendlow 2004 (sales), has no good/bad contrast. Beebe & Shea's Sales case is a Gettier story with extra structure.

## 7. Open points for review

1. **Legal good versions** read as compliance ("meet the ordinance"), which is close to the absence of a breach (B5). Accept this as what a legal norm allows, or require an active act ("register the farm", "file the permit")?
2. **"their action"** in the knowledge question, or a new item field (`action_np`: "the switch") so the question names the action as Beebe & Buckwalter's "the new program" does?
3. **The verbatim classics in the public repo:** commit them (the kmp Ngo verbatim set is already public), or keep them local?
4. **Moral items as strong as Ngo's?** The prototype's moral effects are moderate (a lost paid shift, a harder route for wheelchair users), so that they sit near the nonmoral items' size. Ngo's include deaths and injuries. Moderate keeps the moral vs nonmoral contrast from being driven by magnitude alone, but may weaken S1. The significance question that would measure magnitude is not asked in signatures. Add it back?
