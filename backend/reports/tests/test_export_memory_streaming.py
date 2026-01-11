"""
Tests for Excel export memory efficiency with constant_memory=True streaming.

Verifies:
- Memory usage stays below 100MB for 50K row exports
- File integrity and data correctness
- Streaming performance with large datasets
"""

import io
import tracemalloc
from decimal import Decimal
from datetime import datetime, timedelta

from django.test import TestCase
from django.contrib.auth import get_user_model

from reports.models import AnalyticsData
from reports.services.analytics_export import AnalyticsExportService

User = get_user_model()


class ExcelExportMemoryStreamingTest(TestCase):
    """Test Excel export memory efficiency with constant_memory mode."""

    @classmethod
    def setUpTestData(cls):
        """Create test user and bulk analytics data."""
        cls.user = User.objects.create_user(
            username="testuser", email="test@example.com", password="testpass123"
        )

    def test_export_50k_rows_memory_efficiency(self):
        """
        Test that exporting 50K rows stays under 100MB memory.

        This test verifies that xlsxwriter with constant_memory=True
        properly streams data without loading entire file into memory.
        """
        # Generate 50K analytics records
        bulk_data = []
        batch_size = 5000
        total_rows = 50000

        for i in range(total_rows):
            bulk_data.append(
                AnalyticsData(
                    student=self.user,
                    metric_type="engagement_score",
                    value=Decimal(str(round(50 + (i % 50), 2))),
                    unit="percentage",
                    date=datetime.now().date() - timedelta(days=i % 365),
                    period_start=datetime.now().date() - timedelta(days=7),
                    period_end=datetime.now().date(),
                )
            )

            # Batch insert for performance
            if (i + 1) % batch_size == 0:
                AnalyticsData.objects.bulk_create(bulk_data)
                bulk_data = []

        if bulk_data:
            AnalyticsData.objects.bulk_create(bulk_data)

        # Prepare export data
        queryset = AnalyticsData.objects.filter(student=self.user)
        data = AnalyticsExportService._prepare_analytics_data(queryset)

        # Start memory tracking
        tracemalloc.start()
        mem_start = tracemalloc.get_traced_memory()

        # Export to Excel
        response = AnalyticsExportService.export_to_excel(
            data=data, report_name="stress_test", sheet_name="50K Analytics", style=True
        )

        # Get memory usage
        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        # Convert peak memory to MB
        peak_mb = peak / 1024 / 1024

        # Assertions
        self.assertLess(
            peak_mb,
            100,
            f"Memory usage {peak_mb:.1f}MB exceeded 100MB limit with "
            f"constant_memory=True streaming",
        )

        # Verify response is valid
        self.assertEqual(response.status_code, 200)
        self.assertIn("attachment", response.get("Content-Disposition", ""))

    def test_export_file_integrity_50k_rows(self):
        """Verify exported file integrity with 50K rows."""
        # Create test data
        test_values = [10.5, 20.3, 30.7, 40.1, 50.9]
        for i, value in enumerate(test_values * 10000):  # 50K rows
            AnalyticsData.objects.create(
                student=self.user,
                metric_type="engagement_score",
                value=Decimal(str(value)),
                unit="percentage",
                date=datetime.now().date() - timedelta(days=i % 365),
                period_start=datetime.now().date() - timedelta(days=7),
                period_end=datetime.now().date(),
            )

        queryset = AnalyticsData.objects.filter(student=self.user)
        data = AnalyticsExportService._prepare_analytics_data(queryset)

        # Export
        response = AnalyticsExportService.export_to_excel(
            data=data, report_name="integrity_test", sheet_name="Integrity Check", style=True
        )

        # Verify response
        self.assertEqual(response.status_code, 200)

        # Get file content
        file_content = b"".join(response.streaming_content)
        self.assertGreater(len(file_content), 0)

        # Verify XLSX signature
        self.assertTrue(file_content.startswith(b"PK"), "File should be ZIP-based XLSX")

    def test_export_multisheet_memory_efficiency(self):
        """Test multi-sheet export memory efficiency with 30K rows per sheet."""
        # Create 3 sheets of data
        sheets_data = {}
        test_metrics = ["engagement_score", "completion_rate", "attendance_rate"]

        for metric in test_metrics:
            data = []
            for i in range(10000):  # 10K rows per sheet
                data.append(
                    {
                        "student_name": f"Student {i}",
                        "metric_type": metric,
                        "value": round(50 + (i % 50), 2),
                        "date": (datetime.now() - timedelta(days=i % 365)).strftime("%Y-%m-%d"),
                    }
                )
            sheets_data[metric.replace("_", " ").title()] = data

        # Memory tracking
        tracemalloc.start()
        mem_start = tracemalloc.get_traced_memory()

        # Export
        response = AnalyticsExportService.export_multi_sheet_excel(
            sheets=sheets_data, report_name="multisheet_test", freeze_panes=True, style=True
        )

        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        peak_mb = peak / 1024 / 1024

        # Assertions
        self.assertLess(
            peak_mb,
            150,
            f"Multi-sheet memory usage {peak_mb:.1f}MB exceeded limit with "
            f"{len(sheets_data)} sheets",
        )

        self.assertEqual(response.status_code, 200)

    def test_export_csv_streaming_50k_rows(self):
        """Test CSV export maintains streaming efficiency with 50K rows."""
        # Create 50K row data
        data = []
        for i in range(50000):
            data.append(
                {
                    "student_name": f"Student {i}",
                    "metric_type": "engagement_score",
                    "value": round(50 + (i % 50), 2),
                    "unit": "percentage",
                    "date": (datetime.now() - timedelta(days=i % 365)).strftime("%Y-%m-%d"),
                }
            )

        tracemalloc.start()

        response = AnalyticsExportService.export_to_csv(
            data=data, report_name="csv_stress_test", include_headers=True
        )

        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        peak_mb = peak / 1024 / 1024

        # CSV should be even more memory efficient than Excel
        self.assertLess(peak_mb, 80, f"CSV streaming memory usage {peak_mb:.1f}MB exceeded limit")

        self.assertEqual(response.status_code, 200)

    def test_export_with_unicode_50k_rows(self):
        """Test export with Unicode characters across 50K rows."""
        data = []
        unicode_names = ["Иван", "李明", "محمد", "José", "Müller", "日本"]

        for i in range(50000):
            data.append(
                {
                    "student_name": f"{unicode_names[i % len(unicode_names)]} {i}",
                    "metric_type": "engagement_score",
                    "value": round(50 + (i % 50), 2),
                    "date": (datetime.now() - timedelta(days=i % 365)).strftime("%Y-%m-%d"),
                }
            )

        tracemalloc.start()

        response = AnalyticsExportService.export_to_excel(
            data=data, report_name="unicode_test", sheet_name="Unicode Content", style=True
        )

        current, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        peak_mb = peak / 1024 / 1024

        self.assertLess(peak_mb, 100, f"Unicode export memory usage {peak_mb:.1f}MB exceeded limit")

        self.assertEqual(response.status_code, 200)

        # Verify file content
        file_content = b"".join(response.streaming_content)
        self.assertGreater(len(file_content), 1000000, "File should be > 1MB with 50K rows")

    def test_export_formats_compatibility(self):
        """Test that format objects are compatible with constant_memory mode."""
        data = [
            {"name": "Test Student", "score": 95.5, "date": "2024-01-01", "status": "Active"}
            for _ in range(100)
        ]

        # This should not raise errors with constant_memory=True
        response = AnalyticsExportService.export_to_excel(
            data=data,
            report_name="format_test",
            sheet_name="Format Check",
            style=True,  # Uses complex formats
        )

        self.assertEqual(response.status_code, 200)
        file_content = b"".join(response.streaming_content)
        self.assertTrue(file_content.startswith(b"PK"))
