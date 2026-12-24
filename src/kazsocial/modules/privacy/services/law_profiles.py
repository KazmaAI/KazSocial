"""Law profiles: presets of retention, request deadlines, breach notice and transfer rules per law.

Every profile is a starting point an organisation's own counsel confirms. Each one must be verified
against the current text of the law before it is wired; none of these values is legal advice.
"""

from __future__ import annotations

from dataclasses import dataclass

from kazsocial.kernel.i18n import Bilingual as B

VERIFY = "Verify against the current text before wiring."


@dataclass(frozen=True, slots=True)
class LawProfile:
    """What a data protection law asks of an organisation, as KazSocial applies it."""

    code: str
    title: B
    jurisdiction: str  # ISO 3166-1 alpha-2, or "EU"
    #: Days to answer a data subject request, and the extension the law allows.
    dsr_due_days: int | None = None
    dsr_extension_days: int | None = None
    #: Hours to notify the authority of a breach, when the law sets a number.
    breach_authority_hours: int | None = None
    breach_notify_subjects: bool = True
    #: Whether transfers outside the jurisdiction need a basis (adequacy, contract, approval).
    restricts_transfers: bool = True
    requires_records_of_processing: bool = True
    authority: str = ""
    notes: str = VERIFY
    #: Set only after counsel has checked the profile against the law's current text.
    verified: bool = False


GDPR = LawProfile(
    "gdpr", B("EU General Data Protection Regulation", "اللائحة العامة لحماية البيانات الأوروبية"), "EU",
    dsr_due_days=30, dsr_extension_days=60, breach_authority_hours=72,
    authority="The lead supervisory authority", notes="Regulation (EU) 2016/679. " + VERIFY,
)
SAUDI_PDPL = LawProfile(
    "sa_pdpl", B("Saudi Personal Data Protection Law", "نظام حماية البيانات الشخصية السعودي"), "SA",
    authority="SDAIA", notes="Royal Decree M/19 of 1443 AH, as amended. " + VERIFY,
)
UAE_PDPL = LawProfile(
    "ae_pdpl", B("UAE Personal Data Protection Law", "قانون حماية البيانات الشخصية الإماراتي"), "AE",
    authority="UAE Data Office",
    notes="Federal Decree-Law No. 45 of 2021; free zones have their own laws. " + VERIFY,
)
KUWAIT_DPPR = LawProfile(
    "kw_dppr", B("Kuwait Data Privacy Protection Regulation", "لائحة حماية خصوصية البيانات في الكويت"), "KW",
    authority="CITRA", notes="Issued by CITRA. " + VERIFY,
)
QATAR_PDPPL = LawProfile(
    "qa_pdppl",
    B("Qatar Personal Data Privacy Protection Law", "قانون حماية خصوصية البيانات الشخصية القطري"),
    "QA", notes="Law No. 13 of 2016. " + VERIFY,
)
BAHRAIN_PDPL = LawProfile(
    "bh_pdpl", B("Bahrain Personal Data Protection Law", "قانون حماية البيانات الشخصية البحريني"), "BH",
    notes="Law No. 30 of 2018. " + VERIFY,
)
OMAN_PDPL = LawProfile(
    "om_pdpl", B("Oman Personal Data Protection Law", "قانون حماية البيانات الشخصية العُماني"), "OM",
    notes="Royal Decree No. 6/2022. " + VERIFY,
)
EGYPT_PDPL = LawProfile(
    "eg_pdpl", B("Egypt Personal Data Protection Law", "قانون حماية البيانات الشخصية المصري"), "EG",
    notes="Law No. 151 of 2020. " + VERIFY,
)
JORDAN_PDPL = LawProfile(
    "jo_pdpl", B("Jordan Personal Data Protection Law", "قانون حماية البيانات الشخصية الأردني"), "JO",
    notes="Law No. 24 of 2023. " + VERIFY,
)

#: Every preset, by code.
PROFILES: dict[str, LawProfile] = {p.code: p for p in (
    GDPR, SAUDI_PDPL, UAE_PDPL, KUWAIT_DPPR, QATAR_PDPPL, BAHRAIN_PDPL, OMAN_PDPL, EGYPT_PDPL, JORDAN_PDPL,
)}
