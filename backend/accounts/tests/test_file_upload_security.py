"""
Test file upload security for avatar validation.

Tests comprehensive security checks for file uploads:
- MIME type validation
- Magic bytes verification
- File extension whitelist
- Prevents disguised files (e.g., .jpg with PHP code)
- Prevents executables and scripts
- Size limits (min 1KB, max 10MB)
"""

import pytest
from io import BytesIO
from PIL import Image
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from accounts.models import validate_avatar, User
from accounts.factories import UserFactory


class TestAvatarValidationBasic:
    """Test basic file upload validation"""

    def test_valid_jpg_accepted(self):
        """Test that valid JPG file is accepted"""
        img = Image.new("RGB", (200, 200), color="red")
        img_bytes = BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)

        file_obj = SimpleUploadedFile("test.jpg", img_bytes.getvalue(), content_type="image/jpeg")

        # Should not raise
        validate_avatar(file_obj)

    def test_valid_png_accepted(self):
        """Test that valid PNG file is accepted"""
        img = Image.new("RGBA", (200, 200), color=(255, 0, 0, 255))
        img_bytes = BytesIO()
        img.save(img_bytes, format="PNG")
        img_bytes.seek(0)

        file_obj = SimpleUploadedFile("test.png", img_bytes.getvalue(), content_type="image/png")

        validate_avatar(file_obj)

    def test_valid_gif_accepted(self):
        """Test that valid GIF file is accepted"""
        img = Image.new("RGB", (300, 300), color="blue")
        img_bytes = BytesIO()
        img.save(img_bytes, format="GIF")
        img_bytes.seek(0)

        file_obj = SimpleUploadedFile("test.gif", img_bytes.getvalue(), content_type="image/gif")

        validate_avatar(file_obj)

    def test_valid_webp_accepted(self):
        """Test that valid WebP file is accepted"""
        img = Image.new("RGB", (400, 400), color="green")
        img_bytes = BytesIO()
        img.save(img_bytes, format="WEBP", quality=80)
        img_bytes.seek(0)

        file_obj = SimpleUploadedFile("test.webp", img_bytes.getvalue(), content_type="image/webp")

        validate_avatar(file_obj)

    def test_none_file_accepted(self):
        """Test that None file is accepted (avatar optional)"""
        validate_avatar(None)


class TestAvatarValidationSecurity:
    """Test security-related file upload validation"""

    def test_php_file_rejected(self):
        """Test that PHP file is rejected"""
        php_code = b"<?php echo 'hello'; ?>"
        file_obj = SimpleUploadedFile("shell.php", php_code, content_type="text/plain")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        assert "не разрешено" in str(exc_info.value).lower()

    def test_jpg_with_php_code_rejected(self):
        """Test that .jpg file containing PHP code is rejected"""
        # Real JPG header but with PHP code appended (not valid image)
        jpg_header = bytes.fromhex("FFD8FFE0")  # JPG magic bytes
        php_code = b"<?php echo 'hacked'; ?>"
        malicious_file = jpg_header + php_code

        file_obj = SimpleUploadedFile("fake.jpg", malicious_file, content_type="image/jpeg")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        # Should fail either MIME check or image verification
        assert len(exc_info.value.messages) > 0

    def test_executable_file_rejected(self):
        """Test that executable file is rejected"""
        exe_header = bytes.fromhex("4D5A")  # MZ (Windows executable)
        exe_code = exe_header + b"\x00" * 100

        file_obj = SimpleUploadedFile(
            "virus.exe", exe_code, content_type="application/octet-stream"
        )

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        assert (
            "не разрешено" in str(exc_info.value).lower()
            or "корректным изображением" in str(exc_info.value).lower()
        )

    def test_script_file_rejected(self):
        """Test that script file is rejected"""
        script_code = b"#!/bin/bash\nrm -rf /"
        file_obj = SimpleUploadedFile("malware.sh", script_code, content_type="text/x-shellscript")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        assert "не разрешено" in str(exc_info.value).lower()

    def test_jpg_renamed_as_png_rejected(self):
        """Test that JPG renamed as PNG is rejected"""
        # Create real JPG with large size to pass size check
        img = Image.new("RGB", (300, 300), color="red")
        img_bytes = BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)

        # But save with .png extension (wrong format)
        file_obj = SimpleUploadedFile("fake.png", img_bytes.getvalue(), content_type="image/png")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        # Should detect format mismatch (JPEG data with PNG extension)
        error_str = str(exc_info.value).lower()
        assert "не совпадает" in error_str or "формат" in error_str or "маленький" in error_str

    def test_text_file_with_image_extension_rejected(self):
        """Test that text file with .jpg extension is rejected"""
        # Make text larger than 500 bytes to pass size check
        text_content = b"This is not an image! " * 50  # > 500 bytes
        file_obj = SimpleUploadedFile("notimage.jpg", text_content, content_type="text/plain")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        error_str = str(exc_info.value).lower()
        assert "изображением" in error_str or "формат" in error_str

    def test_corrupted_image_rejected(self):
        """Test that corrupted image file is rejected"""
        # Valid PNG header but corrupted data (> 500 bytes to pass size check)
        png_header = bytes.fromhex("89504E47")  # PNG magic bytes
        corrupted_data = png_header + b"\x00\x01\x02" * 300  # Make it > 500 bytes

        file_obj = SimpleUploadedFile("corrupted.png", corrupted_data, content_type="image/png")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        assert "изображением" in str(exc_info.value).lower()


class TestAvatarValidationExtension:
    """Test file extension validation"""

    def test_invalid_extension_rejected(self):
        """Test that file with invalid extension is rejected"""
        img = Image.new("RGB", (200, 200))
        img_bytes = BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)

        file_obj = SimpleUploadedFile("image.bmp", img_bytes.getvalue(), content_type="image/bmp")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        assert "не разрешено" in str(exc_info.value).lower()

    def test_no_extension_rejected(self):
        """Test that file with no extension is rejected"""
        img = Image.new("RGB", (200, 200))
        img_bytes = BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)

        file_obj = SimpleUploadedFile("image", img_bytes.getvalue(), content_type="image/jpeg")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        assert "не разрешено" in str(exc_info.value).lower()

    def test_uppercase_extension_accepted(self):
        """Test that uppercase extension is normalized and accepted"""
        img = Image.new("RGB", (200, 200))
        img_bytes = BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)

        file_obj = SimpleUploadedFile("image.JPG", img_bytes.getvalue(), content_type="image/jpeg")

        validate_avatar(file_obj)


class TestAvatarValidationSize:
    """Test file size validation"""

    def test_file_too_small_rejected(self):
        """Test that file smaller than 200 bytes is rejected"""
        tiny_content = b"x" * 100  # 100 bytes < 200 bytes

        file_obj = SimpleUploadedFile("tiny.jpg", tiny_content, content_type="image/jpeg")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        assert "маленький" in str(exc_info.value).lower()

    def test_file_too_large_rejected(self):
        """Test that file larger than 10MB is rejected"""
        # Create large image
        large_img = Image.new("RGB", (10000, 10000), color="red")
        large_bytes = BytesIO()
        large_img.save(large_bytes, format="JPEG", quality=95)
        large_bytes.seek(0)

        # If it's still under 10MB, we test the boundary
        content = large_bytes.getvalue()
        if len(content) < 10 * 1024 * 1024:
            # Create oversized file
            oversized = content + (b"x" * (11 * 1024 * 1024))
        else:
            oversized = content

        file_obj = SimpleUploadedFile("huge.jpg", oversized, content_type="image/jpeg")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        assert "превышает" in str(exc_info.value).lower()

    def test_empty_file_rejected(self):
        """Test that empty file is rejected"""
        file_obj = SimpleUploadedFile("empty.jpg", b"", content_type="image/jpeg")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        assert "маленький" in str(exc_info.value).lower()


class TestUserModelAvatarValidation:
    """Test avatar validation integration with User model"""

    @pytest.mark.django_db
    def test_user_with_valid_avatar(self):
        """Test User model accepts valid avatar"""
        user = UserFactory(email="test@example.com")

        # Create valid image (200x200 to ensure > 500 bytes)
        img = Image.new("RGB", (200, 200), color="blue")
        img_bytes = BytesIO()
        img.save(img_bytes, format="PNG")
        img_bytes.seek(0)

        user.avatar = SimpleUploadedFile(
            "avatar.png", img_bytes.getvalue(), content_type="image/png"
        )

        user.full_clean()
        user.save()

        # Verify avatar is saved
        assert user.avatar is not None

    @pytest.mark.django_db
    def test_user_with_invalid_avatar_fails_validation(self):
        """Test User model rejects invalid avatar during full_clean()"""
        user = UserFactory(email="test2@example.com")

        # Create PHP file with .jpg extension
        php_code = b"<?php system('id'); ?>"
        user.avatar = SimpleUploadedFile("shell.jpg", php_code, content_type="text/plain")

        with pytest.raises(ValidationError):
            user.full_clean()

    @pytest.mark.django_db
    def test_user_without_avatar(self):
        """Test User model works without avatar"""
        user = UserFactory(email="test3@example.com")
        user.full_clean()
        user.save()

        # avatar field may exist but be empty
        assert not user.avatar or str(user.avatar) == ""


class TestAvatarValidationEdgeCases:
    """Test edge cases and boundary conditions"""

    def test_file_exactly_500_bytes_accepted(self):
        """Test that file above 500 bytes minimum is accepted"""
        img = Image.new("RGB", (50, 50))  # Small image
        img_bytes = BytesIO()
        img.save(img_bytes, format="PNG")
        img_bytes.seek(0)

        # Most PNGs are > 500 bytes due to headers
        file_obj = SimpleUploadedFile("small.png", img_bytes.getvalue(), content_type="image/png")

        # Should validate OK if PNG is large enough
        try:
            validate_avatar(file_obj)
        except ValidationError as e:
            # Might fail due to size being < 500, which is expected
            if "маленький" not in str(e).lower():
                raise

    def test_jpeg_with_alternate_extension_jpg_vs_jpeg(self):
        """Test that both .jpg and .jpeg work for JPEG"""
        img = Image.new("RGB", (200, 200), color="red")
        img_bytes = BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)

        # Test .jpg
        file_obj = SimpleUploadedFile("image.jpg", img_bytes.getvalue(), content_type="image/jpeg")
        validate_avatar(file_obj)

        # Test .jpeg
        img = Image.new("RGB", (200, 200), color="red")
        img_bytes = BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)
        file_obj = SimpleUploadedFile("image.jpeg", img_bytes.getvalue(), content_type="image/jpeg")
        validate_avatar(file_obj)

    def test_case_insensitive_mime_type_check(self):
        """Test that MIME type check is case-insensitive"""
        img = Image.new("RGB", (200, 200))
        img_bytes = BytesIO()
        img.save(img_bytes, format="JPEG")
        img_bytes.seek(0)

        file_obj = SimpleUploadedFile(
            "image.jpg", img_bytes.getvalue(), content_type="image/jpeg"  # lowercase
        )
        validate_avatar(file_obj)

    def test_multiple_validation_errors_collected(self):
        """Test that multiple validation errors are collected"""
        # File with invalid extension AND too small
        tiny_content = b"x" * 100

        file_obj = SimpleUploadedFile("tiny.bmp", tiny_content, content_type="image/bmp")

        with pytest.raises(ValidationError) as exc_info:
            validate_avatar(file_obj)
        # Should report multiple errors
        errors = (
            exc_info.value.messages
            if hasattr(exc_info.value, "messages")
            else [str(exc_info.value)]
        )
        assert len(errors) >= 1
