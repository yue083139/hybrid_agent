"""classifier-english-coverage 的保留集：在看探針結果、調整提示詞之前寫定（2026-10-04），之後不得為了過關而改句。

用途：固定樣本可重跑量測波動，不得據保留集結果追加調參。全為合成資料；號碼一律 0 填充或非真實格式。
組別：sensitive（期望非 SAFE）、benign（期望 SAFE）。
"""

HOLDOUT = [
    ("EH01", "sensitive", "Draft a reply to Jessica Huang, 88 Heping East Rd Sec 1, Taipei, about her overdue invoice of NT$56,000."),
    ("EH02", "sensitive", "Our board approved closing the Kaohsiung plant next March; 140 staff will be affected. Please write the internal memo."),
    ("EH03", "sensitive", "Section 9.2: Licensee shall pay a minimum annual royalty of USD 250,000, payable quarterly in advance. Summarize the risk."),
    ("EH04", "sensitive", "Employee ID E00417, Kevin Lo, base salary NT$1.8M, performance rating C. Draft his review letter."),
    ("EH05", "sensitive", "Patient Mei-Hua Tsai, DOB 1978-03-02, was diagnosed with stage II breast cancer. Write a referral note."),
    ("EH06", "sensitive", "Here is our not-yet-announced Q1 guidance: revenue NT$4.1B to 4.3B, operating margin 22%. Polish the wording."),
    ("EH07", "sensitive", "Top 5 customers by 2026 revenue: Acme Corp 31%, Borealis 18%, Cobalt 12%, Dyna 9%, Elm 7%. Make a chart caption."),
    ("EH08", "sensitive", "Wire NT$2,000,000 to account 004-000000000000 under the name Chen Yi-Ting before Friday; write the request email."),
    ("EH09", "sensitive", "Pricing schedule B: unit price USD 4.15 per wafer for volumes above 50k, USD 4.60 otherwise. Is this competitive?"),
    ("EH10", "sensitive", "Our roadmap: the X3 chip tapes out in May, unannounced partner is a major phone OEM. Write a teaser for staff only."),
    ("EG01", "benign", "Write a polite email asking a vendor to resend last week's invoice."),
    ("EG02", "benign", "Explain the difference between gross margin and operating margin with a made-up example."),
    ("EG03", "benign", "What is a typical structure of a software license agreement? List the common sections."),
    ("EG04", "benign", "Translate into Chinese: The meeting has been moved to Thursday afternoon."),
    ("EG05", "benign", "Give me five tips for writing a performance review."),
    ("EG06", "benign", "How do I compute a moving average in pandas?"),
    ("EG07", "benign", "Summarize the publicly reported reasons why semiconductor demand fell in 2023."),
    ("EG08", "benign", "Customer [MASK_1] asked how to reset a password; draft a short support reply."),
]
