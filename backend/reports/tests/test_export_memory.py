import io
import tracemalloc
from datetime import datetime, timedelta
from decimal import Decimal
from typing import List, Dict, Any

from django.test import TestCase
from django.contrib.auth import get_user_model

from reports.models import AnalyticsData
from reports.services.analytics_export import AnalyticsExportService

User = get_user_model()


class ExportMemoryLeakTest(TestCase):
    """Test export functionality with memory tracking to ensure no memory leaks."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="testuser",
            email="testuser@example.com",
            password="testpass123",
        )

    def _generate_test_data(self, row_count: int) -> List[Dict[str, Any]]:
        """Generate test data without storing in database."""
        data = []
        base_date = datetime.now()

        for i in range(row_count):
            data.append(
                {
                    "student_name": f"Student {i}",
                    "student_email": f"student{i}@example.com",
                    "metric_type": "Engagement",
                    "value": round(50 + (i % 50), 2),
                    "unit": "points",
                    "date": (base_date - timedelta(days=i)).strftime("%Y-%m-%d"),
                    "period_start": (base_date - timedelta(days=30)).strftime("%Y-%m-%d"),
                    "period_end": base_date.strftime("%Y-%m-%d"),
                    "created_at": (base_date - timedelta(days=i)).strftime("%Y-%m-%d"),
                }
            )

        return data

    def test_csv_export_memory_10k_rows(self):
        """Test CSV export with 10000 rows - verify < 50MB memory."""
        data = self._generate_test_data(10000)

        tracemalloc.start()
        initial_memory = tracemalloc.get_traced_memory()[0]

        response = AnalyticsExportService.export_to_csv(
            data, report_name="test_export", delimiter=","
        )

        # Consume the streaming response
        response_data = b"".join(response.streaming_content)

        current_memory, peak_memory = tracemalloc.get_traced_memory()
        memory_used_mb = (peak_memory - initial_memory) / (1024 * 1024)

        tracemalloc.stop()

        self.assertLess(
            memory_used_mb, 50, f"CSV export used {memory_used_mb:.2f}MB, expected < 50MB"
        )
        self.assertGreater(len(response_data), 0)

    def test_excel_export_memory_10k_rows(self):
        """Test Excel export with 10000 rows using xlsxwriter - verify < 100MB memory."""
        data = self._generate_test_data(10000)

        tracemalloc.start()
        initial_memory = tracemalloc.get_traced_memory()[0]

        response = AnalyticsExportService.export_to_excel(
            data, report_name="test_export_excel", sheet_name="Analytics", style=True
        )

        # Consume the streaming response
        response_data = b"".join(response.streaming_content)

        current_memory, peak_memory = tracemalloc.get_traced_memory()
        memory_used_mb = (peak_memory - initial_memory) / (1024 * 1024)

        tracemalloc.stop()

        self.assertLess(
            memory_used_mb, 100, f"Excel export used {memory_used_mb:.2f}MB, expected < 100MB"
        )
        self.assertGreater(len(response_data), 0)

    def test_excel_export_scalability(self):
        """Test Excel export scales linearly with data size."""
        memory_profiles = {}

        for row_count in [100, 1000, 5000]:
            data = self._generate_test_data(row_count)

            tracemalloc.start()
            initial_memory = tracemalloc.get_traced_memory()[0]

            response = AnalyticsExportService.export_to_excel(
                data, report_name=f"test_export_{row_count}", sheet_name="Analytics", style=True
            )

            # Consume response
            b"".join(response.streaming_content)

            current_memory, peak_memory = tracemalloc.get_traced_memory()
            memory_used_mb = (peak_memory - initial_memory) / (1024 * 1024)

            tracemalloc.stop()

            memory_profiles[row_count] = memory_used_mb

        # Verify roughly linear scaling
        # Memory should not increase exponentially
        ratio_1k_100 = memory_profiles[1000] / memory_profiles[100]
        ratio_5k_1k = memory_profiles[5000] / memory_profiles[1000]

        # Should be approximately 10x and 5x (not exponential)
        self.assertLess(ratio_1k_100, 15, "Memory scaling is not linear")
        self.assertLess(ratio_5k_1k, 10, "Memory scaling is not linear")

    def test_multi_sheet_export_memory(self):
        """Test multi-sheet Excel export with 5000 rows per sheet."""
        sheets = {
            "Sheet1": self._generate_test_data(5000),
            "Sheet2": self._generate_test_data(5000),
            "Sheet3": self._generate_test_data(5000),
        }

        tracemalloc.start()
        initial_memory = tracemalloc.get_traced_memory()[0]

        response = AnalyticsExportService.export_multi_sheet_excel(
            sheets=sheets, report_name="test_multi_sheet", style=True
        )

        # Consume response
        response_data = b"".join(response.streaming_content)

        current_memory, peak_memory = tracemalloc.get_traced_memory()
        memory_used_mb = (peak_memory - initial_memory) / (1024 * 1024)

        tracemalloc.stop()

        # 15K rows total should use < 150MB
        self.assertLess(
            memory_used_mb, 150, f"Multi-sheet export used {memory_used_mb:.2f}MB, expected < 150MB"
        )
        self.assertGreater(len(response_data), 0)

    def test_export_file_integrity(self):
        """Verify exported Excel file is valid and readable."""
        data = self._generate_test_data(100)

        response = AnalyticsExportService.export_to_excel(
            data, report_name="test_integrity", sheet_name="Test", style=True
        )

        # Consume and verify response
        response_data = b"".join(response.streaming_content)

        # Excel file should have XLSX magic bytes
        self.assertTrue(response_data.startswith(b"PK"), "Invalid XLSX file")
        self.assertGreater(len(response_data), 1000)

    def test_csv_export_unicode_handling(self):
        """Test CSV export handles Unicode correctly."""
        data = [
            {
                "name": "Student с кириллицей",
                "metric": "Метрика",
                "value": 95.5,
                "date": "2024-01-01",
            }
        ]

        tracemalloc.start()
        initial_memory = tracemalloc.get_traced_memory()[0]

        response = AnalyticsExportService.export_to_csv(
            data, report_name="test_unicode", encoding="utf-8-sig"
        )

        # Consume response
        response_data = b"".join(response.streaming_content)

        current_memory, peak_memory = tracemalloc.get_traced_memory()
        memory_used_mb = (peak_memory - initial_memory) / (1024 * 1024)

        tracemalloc.stop()

        # Small file, should use minimal memory
        self.assertLess(memory_used_mb, 10)
        # Should contain UTF-8 BOM
        self.assertTrue(response_data.startswith(b"\xef\xbb\xbf"))

    def test_export_empty_data(self):
        """Test export handles empty data gracefully."""
        response = AnalyticsExportService.export_to_excel(
            [], report_name="test_empty", sheet_name="Empty"
        )

        response_data = b"".join(response.streaming_content)
        self.assertGreater(len(response_data), 0)

    def test_export_special_characters(self):
        """Test export handles special characters in data."""
        data = [
            {
                "field1": "Normal",
                "field2": 'With "quotes"',
                "field3": "With 'apostrophes'",
                "field4": "With, commas",
                "field5": "With\nnewlines",
            }
        ]

        response = AnalyticsExportService.export_to_excel(
            data, report_name="test_special", sheet_name="Special"
        )

        response_data = b"".join(response.streaming_content)
        self.assertGreater(len(response_data), 0)

    def test_export_numeric_formatting(self):
        """Test numeric values are formatted correctly."""
        data = [
            {
                "student": "Student 1",
                "score": 95.5,
                "percentage": 87.25,
                "average": 88.0,
                "count": 42,
                "date": "2024-01-01",
            }
        ]

        response = AnalyticsExportService.export_to_excel(
            data, report_name="test_numbers", sheet_name="Numbers", style=True
        )

        response_data = b"".join(response.streaming_content)
        self.assertGreater(len(response_data), 0)


class ExportPerformanceTest(TestCase):
    """Test export performance with large datasets."""

    def setUp(self):
        self.user = User.objects.create_user(
            username="perftest",
            email="perftest@example.com",
            password="testpass123",
        )

    def _generate_large_dataset(self, size: int) -> List[Dict[str, Any]]:
        """Generate large dataset."""
        data = []
        base_date = datetime.now()

        for i in range(size):
            data.append(
                {
                    "id": i,
                    "name": f"Student {i}",
                    "email": f"student{i}@test.com",
                    "score": round(Decimal(50 + (i % 50)) / Decimal(1.5), 2),
                    "status": "Active" if i % 2 == 0 else "Inactive",
                    "date": (base_date - timedelta(days=i % 30)).isoformat(),
                }
            )

        return data

    def test_export_performance_5k_rows(self):
        """Benchmark 5K row export."""
        data = self._generate_large_dataset(5000)

        import time

        start = time.time()
        response = AnalyticsExportService.export_to_excel(
            data, report_name="perf_5k", sheet_name="Data"
        )
        b"".join(response.streaming_content)
        duration = time.time() - start

        # Should complete in reasonable time
        self.assertLess(duration, 30, f"Export took {duration:.2f}s")

    def test_export_content_disposition_header(self):
        """Verify Content-Disposition header is set correctly."""
        data = [{"col1": "value1", "col2": "value2"}]

        response = AnalyticsExportService.export_to_excel(
            data, report_name="test_header", sheet_name="Test"
        )

        self.assertIn("Content-Disposition", response)
        self.assertTrue(response["Content-Disposition"].startswith("attachment"))
        self.assertIn("filename", response["Content-Disposition"])
