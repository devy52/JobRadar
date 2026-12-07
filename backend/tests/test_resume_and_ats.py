"""Tests for lightweight PDF/DOCX resume parsing, multi-domain extraction, and ATS scoring."""

from __future__ import annotations

import io

import docx
import pymupdf
from fastapi import FastAPI
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from tests.conftest import sign_in_local_user


def _build_pdf_bytes(text: str) -> bytes:
    """Create a real in-memory PDF fixture using PyMuPDF."""
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((72, 72), text)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


def _build_docx_bytes(lines: list[str]) -> bytes:
    """Create a real in-memory DOCX fixture using python-docx."""
    document = docx.Document()
    for line in lines:
        document.add_paragraph(line)
    buffer = io.BytesIO()
    document.save(buffer)
    return buffer.getvalue()


async def test_multi_domain_pdf_docx_upload_edit_and_ats_scoring(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify PDF/DOCX parsing and deterministic ATS scoring across India Academia, HR, and Tech."""
    app, _, settings = test_app
    client = await sign_in_local_user(
        app,
        settings,
        email="candidate@example.com",
        name="Candidate",
    )

    try:
        # 1. India Assistant Professor (PDF)
        prof_pdf = _build_pdf_bytes(
            "Dr. Meera Iyer\n"
            "meera.iyer@example.edu | +91-9811122233 | New Delhi, India\n"
            "Summary\n"
            "Dedicated Assistant Professor with 6 years of experience in higher education.\n"
            "Experience\n"
            "Assistant Professor, Delhi University (2020 - Present)\n"
            "Taught 180+ undergraduate students and published 12+ Scopus indexed papers.\n"
            "Improved student pass rate by 18% through updated Curriculum Design and Pedagogy.\n"
            "Education\n"
            "PhD in Economics, UGC NET Qualified\n"
            "Skills\n"
            "Curriculum Design, Pedagogy, Scopus, NAAC, Research Supervision\n"
        )
        prof_resp = await client.post(
            "/api/v1/resumes/upload",
            files={"file": ("meera_academic.pdf", prof_pdf, "application/pdf")},
            data={"label": "Academic Faculty CV"},
        )
        assert prof_resp.status_code == 201, prof_resp.text
        prof_data = prof_resp.json()
        prof_resume_id = prof_data["resume"]["id"]
        prof_profile = prof_data["profile"]["profile"]
        assert "education_academia" in prof_profile["domains"]
        assert "PhD" in prof_profile["credentials"]
        assert "UGC NET" in prof_profile["credentials"]
        assert "New Delhi" in prof_profile["locations"] or "Delhi" in prof_profile["locations"]

        # High ATS score against matching Assistant Professor JD
        prof_match_score = await client.post(
            f"/api/v1/resumes/{prof_resume_id}/ats-score",
            json={
                "jd_text": (
                    "Seeking Assistant Professor in Delhi with PhD and UGC NET. "
                    "Experience in Curriculum Design, Pedagogy, and NAAC accreditation."
                ),
                "required_terms": ["PhD", "UGC NET", "Assistant Professor", "Curriculum Design"],
                "preferred_terms": ["NAAC", "Scopus"],
            },
        )
        assert prof_match_score.status_code == 200
        match_report = prof_match_score.json()
        assert match_report["overall_score"] >= 75
        assert match_report["grade"] == "strong"
        assert match_report["missing_required_keywords"] == []

        # Low ATS score + missing required terms against mismatched HR JD
        prof_mismatch_score = await client.post(
            f"/api/v1/resumes/{prof_resume_id}/ats-score",
            json={
                "jd_text": "Hiring HRBP in Bengaluru for Payroll, Statutory Compliance, and POSH.",
                "required_terms": ["HRBP", "Payroll", "POSH", "Statutory Compliance"],
            },
        )
        assert prof_mismatch_score.status_code == 200
        mismatch_report = prof_mismatch_score.json()
        assert mismatch_report["overall_score"] < 50
        assert set(mismatch_report["missing_required_keywords"]) == {
            "HRBP",
            "Payroll",
            "POSH",
            "Statutory Compliance",
        }

        # 2. India HR Manager (DOCX)
        hr_docx = _build_docx_bytes(
            [
                "Rohan Kulkarni | rohan.hr@example.in | +91-9900011122 | Bengaluru",
                "Summary",
                "HR Manager with 7+ years of experience leading HRBP and Talent Acquisition.",
                "Experience",
                "HR Manager, FinServe India (2019 - Present)",
                "Managed Payroll and Statutory Compliance (PF, ESIC, POSH) for 450+ employees.",
                "Reduced time-to-hire by 25% using Keka and Darwinbox workflows.",
                "Education",
                "MBA in Human Resources, SHRM Certified",
                "Skills",
                "HRBP, Talent Acquisition, Payroll, POSH, Employee Relations, Keka",
            ]
        )
        hr_resp = await client.post(
            "/api/v1/resumes/upload",
            files={
                "file": (
                    "rohan_hr.docx",
                    hr_docx,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )
            },
            data={"label": "HR Manager"},
        )
        assert hr_resp.status_code == 201, hr_resp.text
        hr_profile_resp = hr_resp.json()["profile"]
        assert "human_resources" in hr_profile_resp["profile"]["domains"]
        assert "HRBP" in hr_profile_resp["profile"]["skills"]
        assert "POSH" in hr_profile_resp["profile"]["credentials"]
        assert "Bengaluru" in hr_profile_resp["profile"]["locations"]

        # Editable profile persistence
        edit_resp = await client.put(
            f"/api/v1/profiles/{hr_profile_resp['id']}",
            json={"work_modes": ["hybrid", "onsite"], "locations": ["Bengaluru", "Pune"]},
        )
        assert edit_resp.status_code == 200
        assert edit_resp.json()["profile"]["locations"] == ["Bengaluru", "Pune"]
        assert edit_resp.json()["profile"]["work_modes"] == ["hybrid", "onsite"]

        # 3. Full-Stack Engineer (TXT)
        tech_txt = (
            b"Ananya Verma\nananya.dev@example.com | +91-9123456789 | Remote, India\n"
            b"Summary\nFull-Stack Engineer with 4 years of experience building web apps.\n"
            b"Experience\nSoftware Engineer, CloudLabs (2022 - Present)\n"
            b"Built REST API services with Python, FastAPI, PostgreSQL, and React.\n"
            b"Education\nB.Tech Computer Science\n"
            b"Skills\nPython, FastAPI, React, TypeScript, PostgreSQL, Docker\n"
        )
        tech_resp = await client.post(
            "/api/v1/resumes/upload",
            files={"file": ("ananya_tech.txt", tech_txt, "text/plain")},
        )
        assert tech_resp.status_code == 201, tech_resp.text
        tech_profile = tech_resp.json()["profile"]["profile"]
        assert "tech" in tech_profile["domains"]
        assert "Python" in tech_profile["skills"]
        assert "remote" in tech_profile["work_modes"]
    finally:
        await client.aclose()


async def test_indian_hindi_teacher_resume_avoids_false_positives(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify Hindi PGT/TGT PDF handles UGC-NET hyphens and avoids MD/senior false positives."""
    app, _, settings = test_app
    client = await sign_in_local_user(
        app,
        settings,
        email="anita.teacher@example.com",
        name="Anita Teacher",
    )

    try:
        teacher_pdf = _build_pdf_bytes(
            "ANITA YADAV\n"
            "PGT / TGT Hindi Teacher\n"
            "7093196630 | anitayv4@example.com | Hyderabad, Telangana\n"
            "CAREER OBJECTIVE\n"
            "Seeking a PGT/TGT position to foster fluency in senior school students.\n"
            "KEY STRENGTHS\n"
            "Excellent Hindi language proficiency and interactive teaching skills.\n"
            "TEACHING EXPERIENCE\n"
            "Hindi Teacher (Classes II - IV) | St. Ann's High School (ICSE), Hyderabad\n"
            "ACADEMIC QUALIFICATIONS\n"
            "CTET (Qualified) | CBSE | 2026\n"
            "B.Ed. | Indira Gandhi University | 2023\n"
            "UGC-NET (Qualified) | University Grants Commission, New Delhi | Dec 2020\n"
            "M.A. (Hindi) | Osmania University, Hyderabad | 2015\n"
            "B.A. | MD University, Rohtak, Haryana | 2001\n"
        )
        resp = await client.post(
            "/api/v1/resumes/upload",
            files={"file": ("anita_hindi_teacher.pdf", teacher_pdf, "application/pdf")},
            data={"label": "PGT Hindi Teacher"},
        )
        assert resp.status_code == 201, resp.text
        profile_id = resp.json()["profile"]["id"]
        profile = resp.json()["profile"]["profile"]

        assert profile["full_name"] == "ANITA YADAV"
        assert profile["email"] == "anitayv4@example.com"
        assert profile["current_location"] == "Hyderabad"
        assert "Hindi" in profile["languages"]
        assert profile["preferred_countries"] == ["IN"]
        assert profile["include_global_remote_feeds"] is False

        assert "education_academia" in profile["domains"]
        assert "healthcare" not in profile["domains"]
        assert {"UGC NET", "CTET", "B.Ed"}.issubset(set(profile["credentials"]))
        assert "MD" not in profile["credentials"]
        assert "MD" not in profile["education"]
        assert "Hindi Teacher" in profile["target_titles"]
        assert profile["seniority_tier"] != "senior"
        assert {"summary", "skills", "experience", "education"}.issubset(
            set(profile["sections_detected"])
        )

        # Full profile override + idempotent sync to 'Profile Search' default preset
        update_resp = await client.put(
            f"/api/v1/profiles/{profile_id}",
            json={
                "expected_salary_min": 420000,
                "notice_period": "Immediate",
                "work_modes": ["onsite", "hybrid"],
                "locations": ["Hyderabad"],
                "languages": ["Hindi", "English"],
            },
        )
        assert update_resp.status_code == 200, update_resp.text
        updated_profile = update_resp.json()["profile"]
        assert updated_profile["expected_salary_min"] == 420000
        assert updated_profile["notice_period"] == "Immediate"

        sync_1 = await client.post(f"/api/v1/profiles/{profile_id}/sync-preset")
        assert sync_1.status_code == 200, sync_1.text
        preset_1 = sync_1.json()
        assert preset_1["name"] == "Profile Search"
        assert preset_1["is_default"] is True
        assert preset_1["filters"]["allowed_cities"] == ["Hyderabad"]
        assert preset_1["filters"]["min_salary"] == 420000
        assert preset_1["filters"]["include_global_remote_feeds"] is False

        sync_2 = await client.post(f"/api/v1/profiles/{profile_id}/sync-preset")
        assert sync_2.status_code == 200
        assert sync_2.json()["id"] == preset_1["id"]
    finally:
        await client.aclose()


async def test_fresher_student_resume_zero_experience_and_parses_skills_certs(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Ensure Education dates do not inflate experience and Skills/Certifications parse fully."""
    app, _, settings = test_app
    client = await sign_in_local_user(
        app,
        settings,
        email="fresher.student@example.com",
        name="Fresher Student",
    )

    try:
        student_pdf = _build_pdf_bytes(
            "Aarav Sharma\n"
            "aarav@example.com | +91-9876543210 | Hyderabad, India\n"
            "linkedin.com/in/aarav-sharma | https://github.com/aarav-dev\n"
            "Summary\n"
            "Final year B.Tech Computer Science student passionate about backend and web systems.\n"
            "Education\n"
            "B.Tech in Computer Science | IIIT Hyderabad | 2022 - 2026 | CGPA: 8.9/10\n"
            "Intermediate (10+2), 2020 - 2022\n"
            "Technical Skills\n"
            "Languages: Python, C++, TypeScript, SQL\n"
            "Frameworks: React, Tailwind CSS, FastAPI\n"
            "Certifications\n"
            "AWS Certified Cloud Practitioner - Amazon Web Services (2025)\n"
            "Google Data Analytics Certificate | Coursera\n"
        )
        resp = await client.post(
            "/api/v1/resumes/upload",
            files={"file": ("aarav_fresher.pdf", student_pdf, "application/pdf")},
            data={"label": "Student Resume"},
        )
        assert resp.status_code == 201, resp.text
        profile_id = resp.json()["profile"]["id"]
        profile = resp.json()["profile"]["profile"]

        assert profile["total_years_experience"] == 0.0
        assert {"C++", "Tailwind CSS", "Python", "React"}.issubset(set(profile["skills"]))
        assert any(
            "AWS Certified Cloud Practitioner" in cred for cred in profile["credentials"]
        )
        assert any(
            "Google Data Analytics Certificate" in cred for cred in profile["credentials"]
        )
        link_labels = {item["label"]: item["url"] for item in profile["links"]}
        assert link_labels["LinkedIn"] == "https://linkedin.com/in/aarav-sharma"
        assert link_labels["GitHub"] == "https://github.com/aarav-dev"
        assert any(
            e["degree"] == "B.Tech" and "IIIT Hyderabad" in e["school"]
            for e in profile["education_detailed"]
        )
        assert any(
            "AWS Certified Cloud Practitioner" in c["name"]
            and c["issuing_organization"] == "Amazon Web Services"
            for c in profile["certifications_detailed"]
        )

        # Updating detailed certifications & education syncs summary arrays automatically
        upd = await client.put(
            f"/api/v1/profiles/{profile_id}",
            json={
                "certifications_detailed": [
                    {
                        "name": "CKA",
                        "issuing_organization": "CNCF",
                        "issue_date": "2026",
                        "expiration_date": "",
                        "credential_id": "LF-123",
                        "credential_url": "https://cncf.io/verify/LF-123",
                    }
                ],
                "education_detailed": [
                    {
                        "school": "IIIT Hyderabad",
                        "degree": "B.Tech",
                        "field_of_study": "Computer Science",
                        "start_year": "2022",
                        "end_year": "2026",
                        "grade": "8.9/10",
                    }
                ],
            },
        )
        assert upd.status_code == 200
        assert upd.json()["profile"]["credentials"] == ["CKA"]
        assert upd.json()["profile"]["education"] == ["B.Tech"]
    finally:
        await client.aclose()


async def test_grouped_phone_username_links_and_resume_delete_promotion(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify grouped phone extraction, username-to-URL synthesis, and active resume deletion."""
    app, _, settings = test_app
    client = await sign_in_local_user(
        app,
        settings,
        email="phone.links@example.com",
        name="Phone Links Tester",
    )
    try:
        r1 = await client.post(
            "/api/v1/resumes/upload",
            files={
                "file": (
                    "first.txt",
                    (
                        b"Riya Verma\nHyderabad 500081 | +91 987 654 3210\n"
                        b"Education\nB.Tech Computer Science (2020 - 2024)\n"
                    ),
                    "text/plain",
                )
            },
            data={"label": "First Resume"},
        )
        assert r1.status_code == 201, r1.text
        r1_id = r1.json()["resume"]["id"]
        assert r1.json()["profile"]["profile"]["phone"] == "+91 987 654 3210"

        r2 = await client.post(
            "/api/v1/resumes/upload",
            files={
                "file": (
                    "second.txt",
                    (
                        b"Riya Verma\nBengaluru | +91-9876-543-210\n"
                        b"GitHub: riya-codes | LinkedIn: riyaverma99\n"
                        b"Skills\nPython, React\n"
                    ),
                    "text/plain",
                )
            },
            data={"label": "Second Resume"},
        )
        assert r2.status_code == 201, r2.text
        r2_id = r2.json()["resume"]["id"]
        p2 = r2.json()["profile"]["profile"]
        assert p2["phone"] == "+91-9876-543-210"
        by_label = {item["label"]: item for item in p2["links"]}
        assert by_label["GitHub"]["url"] == "https://github.com/riya-codes"
        assert by_label["GitHub"]["needs_confirmation"] is True
        assert by_label["LinkedIn"]["url"] == "https://linkedin.com/in/riyaverma99"
        assert by_label["LinkedIn"]["needs_confirmation"] is True

        # Deleting active resume promotes First Resume; deleting First yields 404 on active profile
        del_r2 = await client.delete(f"/api/v1/resumes/{r2_id}")
        assert del_r2.status_code == 204
        listed = (await client.get("/api/v1/resumes")).json()["items"]
        assert len(listed) == 1
        assert listed[0]["id"] == r1_id
        assert listed[0]["is_active"] is True

        del_r1 = await client.delete(f"/api/v1/resumes/{r1_id}")
        assert del_r1.status_code == 204
        assert (await client.get("/api/v1/resumes")).json()["items"] == []
        assert (await client.get("/api/v1/profiles/active")).status_code == 404
    finally:
        await client.aclose()


async def test_ai_ml_multiline_resume_summary_education_certs_and_suggested_titles(
    test_app: tuple[FastAPI, async_sessionmaker[AsyncSession], Settings],
) -> None:
    """Verify multi-line Summary, Education, Certifications, Skills, and Suggested Titles."""
    app, _, settings = test_app
    client = await sign_in_local_user(
        app,
        settings,
        email="aiml.resume@example.com",
        name="AI ML Candidate",
    )
    try:
        pdf_bytes = _build_pdf_bytes(
            "DEVVRAT YADAV\n"
            "devy522003@gmail.com | +91 9908745652 | LinkedIn: devvrat523 | GitHub: devy52\n"
            "SUMMARY\n"
            "AI/ML Engineer (B.Tech, CSE - AI & ML) who builds deterministic RAG pipelines.\n"
            "Builds real-time pattern recognition systems (YOLOv8, RetinaFace).\n"
            "TECHNICAL SKILLS\n"
            "Generative AI & LLMs: Retrieval-Augmented Generation (RAG), LangChain, LLM\n"
            "Orchestration, Prompt Engineering, NLP, Gemini API\n"
            "ML & Computer Vision: PyTorch, Scikit-learn, YOLOv8, RetinaFace, OpenCV\n"
            "Core Competencies: Deterministic AI Workflows, Algorithm\n"
            "Design, Edge Case Analysis\n"
            "EDUCATION\n"
            "VNR Vignana Jyothi Institute of Engineering & Technology\n"
            "Hyderabad\n"
            "B.Tech - CSE (Artificial Intelligence & Machine Learning)\n"
            "May 2021 - Jun 2025\n"
            "GPA 8.3 / 10\n"
            "CERTIFICATIONS\n"
            "IBM RAG and Agentic AI Professional Certificate V3, Coursera\n"
            "Aug 2026\n"
            "- RAG, Agentic AI, LangGraph\n"
            "Certified Data Science Associate Program, ICTRD\n"
            "https://linkedin.com/in/devvrat523\n"
            "https://github.com/devy52\n"
            "https://devy52.github.io/devvrat523\n"
        )
        resp = await client.post(
            "/api/v1/resumes/upload",
            files={"file": ("aiml_resume.pdf", pdf_bytes, "application/pdf")},
        )
        assert resp.status_code == 201, resp.text
        resume_id = resp.json()["resume"]["id"]
        profile = resp.json()["profile"]["profile"]

        assert profile["summary_snippet"].startswith("AI/ML Engineer (B.Tech")
        assert "devy522003@gmail.com" not in profile["summary_snippet"]

        assert profile["education"] == ["B.Tech"]
        assert "LLM" not in profile["education"]
        assert len(profile["education_detailed"]) == 1
        edu = profile["education_detailed"][0]
        assert edu["school"] == "VNR Vignana Jyothi Institute of Engineering & Technology"
        assert edu["degree"] == "B.Tech"
        assert "Artificial Intelligence" in edu["field_of_study"]
        assert edu["start_year"] == "May 2021"
        assert edu["end_year"] == "Jun 2025"
        assert edu["grade"] == "8.3 / 10"

        assert len(profile["certifications_detailed"]) == 2
        cert0, cert1 = profile["certifications_detailed"]
        assert cert0["name"] == "IBM RAG and Agentic AI Professional Certificate V3"
        assert cert0["issuing_organization"] == "Coursera"
        assert cert0["issue_date"] == "Aug 2026"
        assert cert1["name"] == "Certified Data Science Associate Program"
        assert cert1["issuing_organization"] == "ICTRD"

        assert "Retrieval-Augmented Generation (RAG)" in profile["skills"]
        assert "LLM Orchestration" in profile["skills"]
        assert "AI/ML Engineer" in profile["target_titles"]
        assert {
            "Generative AI Engineer",
            "Machine Learning Engineer",
            "Computer Vision Engineer",
        }.issubset(set(profile["suggested_titles"]))

        labels = {item["label"]: item["url"] for item in profile["links"]}
        assert labels["Portfolio"] == "https://devy52.github.io/devvrat523"

        reparse_resp = await client.post(f"/api/v1/resumes/{resume_id}/reparse")
        assert reparse_resp.status_code == 200
        assert reparse_resp.json()["profile"]["education"] == ["B.Tech"]
    finally:
        await client.aclose()
