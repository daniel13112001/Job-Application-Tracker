import unittest

from job_tracker_agent.extract import infer_status, infer_company, infer_role


class ExtractTests(unittest.TestCase):
    def test_status_denied(self) -> None:
        status = infer_status(
            "Update on your application",
            "Unfortunately we are not moving forward with your candidacy.",
        )
        self.assertEqual(status, "denied")

    def test_status_interview(self) -> None:
        status = infer_status(
            "Interview invitation",
            "Please share your availability for a phone screen interview.",
        )
        self.assertEqual(status, "interview")

    def test_infer_company_from_sender(self) -> None:
        company = infer_company("Stripe Recruiting <jobs@stripe.com>", "Application")
        self.assertEqual(company, "Stripe Recruiting")

    def test_infer_role_from_subject(self) -> None:
        role = infer_role("Your application for Backend Engineer", "Hello")
        self.assertIn("Backend Engineer", role)


if __name__ == "__main__":
    unittest.main()
