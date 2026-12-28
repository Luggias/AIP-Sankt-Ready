"""The universities whose addresses may register (#120)."""

import pytest

from domain.universities import UNIVERSITIES, mailbox, name_of, of_email, same_mailbox


@pytest.mark.parametrize(
    ("email", "key"),
    [
        ("anna.muster@student.unisg.ch", "unisg.ch"),
        ("anna.muster@unisg.ch", "unisg.ch"),  # staff may join too
        ("amuster@ethz.ch", "ethz.ch"),
        ("amuster@student.ethz.ch", "ethz.ch"),
        ("anna.muster@uzh.ch", "uzh.ch"),
        ("anna.muster@stud.unibas.ch", "unibas.ch"),
        ("anna.muster@students.unibe.ch", "unibe.ch"),
        ("Anna.Muster@Student.ETHZ.ch", "ethz.ch"),
        ("alumni@unisg.ch", "unisg.ch"),  # only the domain counts, not the name before the @
    ],
)
def test_an_address_belongs_to_the_university_of_its_domain(email: str, key: str):
    found = of_email(email)
    assert found is not None and found.key == key


@pytest.mark.parametrize(
    "email",
    [
        "anna@gmail.com",
        "anna@ethz.ch.evil.com",  # the list is compared from the end of the domain
        "anna@myethz.ch",  # whole labels only
        "anna@student.example.com",  # "student" alone is not enough
        "anna@alumni.unisg.ch",  # no longer at the university (decision CS 1, 28.12.2026)
        "anna@a3.epfl.ch",  # the alumni of EPFL
        "anna@vseth.ethz.ch",  # run by a student association, not by the university
        "anna@inf.ethz.ch",  # an institute: on request
        "anna@stud.ethz.ch",  # only the domains that exist
        "anna@a.b.unil.ch",  # the UNIL has a mail server for every subdomain
        "anna@ch",
        "anna@.ethz.ch",
        "anna@a..ethz.ch",
        "anna@-a.ethz.ch",
        "anna@a_b.ethz.ch",
        "anna@ü.ethz.ch",
        "anna@evil.com ethz.ch",
        "anna@ethz.ch.",
        "ethz.ch",
        "@",
        "",
    ],
)
def test_other_domains_belong_to_none(email: str):
    assert of_email(email) is None


def test_the_two_addresses_of_eth_are_one_mailbox():
    assert mailbox("amuster@student.ethz.ch") == mailbox("AMuster@ethz.ch") == "amuster@ethz.ch"
    both = {"amuster@ethz.ch", "amuster@student.ethz.ch"}
    assert set(same_mailbox("amuster@ethz.ch")) == set(same_mailbox("amuster@student.ethz.ch"))
    assert set(same_mailbox("amuster@ethz.ch")) == both


@pytest.mark.parametrize(
    "email", ["anna.muster@student.unisg.ch", "anna.muster@unisg.ch", "anna@stud.unibas.ch"]
)
def test_every_other_address_is_its_own_mailbox(email: str):
    assert mailbox(email) == email
    assert same_mailbox(email) == (email,)


def test_keys_and_domains_are_unique():
    assert len({u.key for u in UNIVERSITIES}) == len(UNIVERSITIES) == 12
    domains = [d for u in UNIVERSITIES for d in u.domains]
    assert len(set(domains)) == len(domains)
    assert all(u.key in u.domains for u in UNIVERSITIES)


def test_a_university_taken_off_the_list_still_has_a_name():
    assert name_of("ethz.ch") == "ETH Zurich"
    assert name_of("gone.ch") == "gone.ch"
