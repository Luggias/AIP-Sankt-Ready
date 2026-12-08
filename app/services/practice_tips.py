"""#53: a practice tip per criterion of the feedback sheet, shown with the two weakest on the
ratings page.

Fixed texts, no LLM (decision in the weekly of 2.12.2026). Kept in the app by CS 2, not in BWL 3's
module (decision Lukas, 8.12.2026); the criteria themselves, their labels and anchors stay BWL 3's
(domain/ratings_blacklist.SUB_CRITERIA). tests/api/test_ratings_page.py checks that every criterion
has a tip, so a new one in the module cannot go without.
"""

from domain import ratings_blacklist
from domain.types import Format, Track

TIPS: dict[str, str] = {
    # case study, consulting
    "structuring": (
        "Before you answer, draw an issue tree with 3 to 4 branches that do not overlap, and "
        "say which branch you test first and why."
    ),
    "math": (
        "Do 10 minutes of case math every day: percentages, growth rates and big numbers in "
        "steps of a thousand. Say each step out loud."
    ),
    "judgement": (
        "After every number, add one sentence: what does it mean for the client? End each part "
        "of the case with a so-what."
    ),
    "creativity": (
        "Brainstorm in buckets (internal and external, cost and revenue) first, then fill each "
        "one. Several fitting ideas beat one long list."
    ),
    "synthesis": (
        "End with the answer first, then two or three reasons and the next step. Practise it in"
        " 30 seconds, as if the partner just walked in."
    ),
    "case_leadership": (
        "Propose the next step yourself instead of waiting: «I would now look at costs, does "
        "that work for you?» Adapt when new data comes in."
    ),
    # case study, investment banking
    "model_setup": (
        "Set up the model before you compute: inputs, steps and output, in that order, and talk"
        " through each line as you write it."
    ),
    "accuracy": (
        "Check every result against a rough estimate before you say it. A wrong order of "
        "magnitude costs more than a slow answer."
    ),
    "interpretation": (
        "For each result, say what it means for the deal: price, risk or structure. Practise "
        "explaining one model output in two sentences."
    ),
    "commercial_judgement": (
        "Read one deal announcement a day and note in one line what drives the value of the "
        "company and why the buyer pays that price."
    ),
    # case study, private equity
    "investment_thesis": (
        "Write the thesis in three bullets: why this company, why now, how the fund makes "
        "money. Then look for data that could break it."
    ),
    "value_drivers": (
        "List the drivers (growth, margin, multiple, debt) and size each one roughly. Rank them"
        " before you go into detail."
    ),
    "risks": (
        "For each driver, name what could go wrong and one way to reduce it. Two well-argued "
        "risks beat a list of ten."
    ),
    "returns_math": (
        "Practise the IRR rules of thumb (2x in 3 years is about 26 %, in 5 about 15 %) until "
        "you can use them without thinking."
    ),
    # case study, law
    "issue_spotting": (
        "Read the facts twice: once for the story, once with a list of the legal fields. Note "
        "every issue before you assess the first one."
    ),
    "legal_method": (
        "Follow the same order every time: rule, requirements, facts, conclusion. Practise it "
        "on short cases until it is automatic."
    ),
    "legal_assessment": (
        "For each conclusion, name the strongest counterargument and say why it does not hold. "
        "Back your view with the wording of the law."
    ),
    "client_advice": (
        "End with what the client should do: two or three options, their risks, and your "
        "recommendation in plain words."
    ),
    # case study, other tracks
    "problem_definition": (
        "Restate the question in your own words and ask what success looks like before you "
        "start. Agree on it with the interviewer."
    ),
    "analysis": (
        "Pick the two or three questions that matter most and go deep there, instead of "
        "touching everything on the surface."
    ),
    # technical
    "mental_math": (
        "Practise 10 minutes a day without a calculator: percentages, squares up to 25, and "
        "dividing by 7 and 9. Use rounding as a shortcut."
    ),
    "market_sizing": (
        "Practise one market sizing a day: choose top-down or bottom-up, say your assumptions, "
        "and check the result with a second way."
    ),
    "chart_reading": (
        "For each chart, first read the title, axes and units, then say the one message it "
        "shows in a sentence. Practise with charts from the news."
    ),
    "business_knowledge": (
        "Follow one industry a week: its business model, main players and current trends. Read "
        "the business pages daily."
    ),
    "accounting": (
        "Practise how one change (e.g. depreciation up by 10) flows through the three "
        "statements, until you can explain it without notes."
    ),
    "valuation": (
        "For DCF, multiples and LBO, know when to use each and its main weakness. Practise "
        "explaining each one in a minute."
    ),
    "ma_lbo": (
        "Explain a deal from every side: buyer, seller, lenders. Practise accretion and "
        "dilution and the steps of an LBO out loud."
    ),
    "market_knowledge": (
        "Know the current level of the main indices, rates and one recent deal, and have your "
        "own view on where they are heading."
    ),
    "lbo_mechanics": (
        "Walk through a simple LBO on paper: purchase price, debt, cash flows, exit. Name which"
        " lever drives the returns the most."
    ),
    "returns_valuation": (
        "Practise quick IRR and multiple estimates and explain what moves them: entry price, "
        "growth, margin, debt and exit."
    ),
    "deal_process": (
        "Know the steps of a deal from sourcing to exit and how a fund is set up (GP, LP, fees,"
        " carry). Explain them in your own words."
    ),
    "industry_knowledge": (
        "Pick the industries of your target firms and read about them weekly: drivers, recent "
        "deals and your own view."
    ),
    "legal_knowledge": (
        "Revise the basics of the relevant law with short cases, and follow one recent decision"
        " a week in your field."
    ),
    "legal_language": (
        "Say each point in one precise legal term and then in plain words. Avoid filler and "
        "vague words like «somehow»."
    ),
    "commercial_awareness": (
        "For each legal question, ask what it means for the client's business: cost, time or "
        "risk. Read the business news with that in mind."
    ),
    "domain_knowledge": (
        "Make a list of the basics of your field and test yourself on them with flash cards, "
        "then go one step beyond each."
    ),
    "problem_solving": (
        "Practise typical tasks of your field under time pressure. When stuck, say what you "
        "know and try a simpler case first."
    ),
    "analytical_thinking": (
        "State your assumptions before you conclude, and check one consequence of your answer. "
        "Practise with logic puzzles."
    ),
    "application": (
        "After learning a concept, find two new situations where it applies and explain it "
        "there. Practise with unfamiliar questions."
    ),
    # personal fit
    "motivation": (
        "Write down why this field and this firm in three specific reasons, each with a moment "
        "from your own life. Avoid what any candidate could say."
    ),
    "story": (
        "Tell your story in 90 seconds: where you come from, two turning points, why this job "
        "now. Practise it until it sounds natural."
    ),
    "behavioural": (
        "Prepare five examples with the STAR method (situation, task, action, result) and add "
        "what you learned. Keep each under two minutes."
    ),
    "firm_knowledge": (
        "Read the firm's recent news and deals, talk to someone who works there, and prepare "
        "two questions only an insider would ask."
    ),
    # general impression
    "presence": (
        "Practise with new partners: sit up, keep eye contact, and start with a short, friendly"
        " sentence. Record yourself once to see how you come across."
    ),
    "communication": (
        "Answer first, then give the details. Pause before you speak, and check now and then "
        "whether the interviewer is following."
    ),
}


def tip(key: str) -> str | None:
    return TIPS.get(key)


def sessions_for(key: str) -> list[tuple[Format, Track]]:
    """The format and track of every feedback sheet that has this criterion, in the order of the
    two enums: the sessions that train it, for the hint in «Book a slot». A rating takes the
    session's track (#49), so the format alone is not enough: Mental math is only in the
    technical sheet of consulting (review of #70 by CS 1)."""
    sheets = ratings_blacklist.SUB_FEEDBACK
    return [(f, t) for f in Format for t in Track if key in sheets.get(f, {}).get(t, ())]
