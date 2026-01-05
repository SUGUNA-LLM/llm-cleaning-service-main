from pii_redactor import PIIRedactor
import json

sample = r"""
(organization)
(organization)
(organization)
OFFICE OF THE (designation) OF INCOME TAX
NON CORP CIRCLE 19(1) (location)
(address)

AHMED (name)
07/04 SECRETARIAT (address)
(location).
(location) 600010,(name) Nadu
India
PAN: AY: Order No: Dated:
(pan) 2017-18 ITBA/AST/S/143(3)/2019-20/(account)(1) (date)
Name of the assessee AHMED (name)
Address of the assessee 07/04 SECRETARIAT (address)
(location)., (location) 600010, (name) Nadu,
India
Status INDIVIDUAL
Range/Circle/Ward NON CORP CIRCLE 19(1) (location)
Resident/Resident but not Ordinary resident/ Resident
Non-resident
Date of Hearing (date), (date), (date), (date),
(date)
Section/Sub-section under which assessment is 143(3)
made
Date of Order (date)
ASSESSMENT ORDER
*694822120001ABTI*
The assessee is an individual. He had e-filed his original return of income
on (date) declaring (address)

selected for Complete scrutiny by CASS for the following reasons 
Abnormal increase in cash deposits during demonetisation period as
compare (address)

was issued on (date) and duly served on the assessee on
(date).
It is seen from the Statement of Financial Transactions filed by the banks
that the assesse had made the following cash deposits in his bank
accounts during the demonetization period (date) (address)

ROOM NO:423A,FOURTH FLOOR, (location)-WANAPARTHY (address)(location), (name)
Nadu, 600034
Email: (location).(email), Office Phone:(account)
* The Notice/Letter/Order (address) of Income Tax Notice
prescribedbyCircularNo.19/2019dt.14August2019.
(pan)- AHMED (name)
A.Y. 2017-18
ITBA/AST/S/143(3)/2019-20/(account)(1)
A/C (address)
Bankwith NatureBranch deposit (Rs.)
Kilpauk,
IOB 057101000018209SB (location) 963,000
Kilpauk,
IOB 057101000007148SB (location) 2,004,000
In order (address)

wereissued by this office u/s 142(1) dtd (date) and 29/08/2019and
were duly served on the assesse on (date) at 07:04:02 PM through
email, asking for the source of the cash deposit, evidence thereof and (address)

comply (address)

Accordingly, a show cause was issued dated (date) asking the
assesse (address)

be deemed (address)

The assesse responded (address)

submission dated (date) stating,
"With reference (address)

submitted that Dr. Ahmed (name) is a senior surgeon and retired as Head of
the Department, gastroenterology from Govt. Medical Hospital, (location).
He is practising for the past 50 years."
Alongwith this, the assessee attached a copy of the Response submitted
for Cash Transactions 2016, merely supplying the following:
(pan)- AHMED (name)
A.Y. 2017-18
ITBA/AST/S/143(3)/2019-20/(account)(1)
Remarks
column of
A/C (address)
Bank with Nature Branch deposit (Rs.)sheet
"Cash balance,
past savings,
professional
income and
Kilpauk, also from family
IOB (account) SB (location) 963,000 arrangements"
"Cash balance,
past savings,
professional
income and
Kilpauk, also from family
IOB (account) SB (location) 20,04,000 arrangements"
It is (address)

support of the above remarks. The assessee may be practising as a
senior surgeon for the past 50 years, as claimed, however the Act does
not make any distinction on this count. The onus was still on the assesse
(address)


essary (address)


Accordingly, attention is drawn (address)

states the following:
(pan)- AHMED (name)
A.Y. 2017-18
ITBA/AST/S/143(3)/2019-20/(account)(1)
S. 69A. Where in any financial year the assessee is found (address)

owner of any money, bullion, jewellery or other valuable article and such
money, bullion, jewellery or valuable article is not recorded in the books
of account, if any, maintained by him for any source of income, and the
assessee offers no explanation about the nature and source of
acquisition of the money, bullion, jewellery or other valuable article, or
the explanation offered by him is not, in the opinion of the Assessing
Officer, satisfac(address)

other valuable article may be deemed (address)

for such financial year.
Accordingly, assessment is completed u/s 143(3) of the I.T. Act, 1961 by
making the following addition :
Returned income Rs. 25,18,150
Addition
unexplained money u/s 69A Rs 29,67,000/-*
Income Assessed u/s 143(3) Rs.5485150/-
*(address)

Computation sheet enclosed separately.
Interest u/s 234A, 234B and 234C charged as per provisions of Income
Tax Act 1961.
Penalty notice issued u/s 272A(1)(d) for non compliance of notice u/s
142(1) dated (date)
Penalty notice issued u/s 271AAC in respect of income determined u/s
(pan)- AHMED (name)
A.Y. 2017-18
ITBA/AST/S/143(3)/2019-20/(account)(1)
section 69A
SHUBHI MISHRA
NON CORP CIRCLE 19(1) (location)
Copy (address)

Assessee
SHUBHI MISHRA
NON CORP CIRCLE 19(1) (location)
refer Digital Signature at the bottom of the page)
"""

r = PIIRedactor()
redacted, log = r.redact_pii(sample)
print("---REDACTED CONTENT---")
print(redacted)
print("\n---REDACTION LOG---")
print(json.dumps(log, ensure_ascii=False, indent=2))
