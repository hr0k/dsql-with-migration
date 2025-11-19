import time
from datetime import UTC, datetime


class TestMaskSensitiveInfo:
    """Tests for mask_sensitive_info function"""

    def test_mask_password_parameter(self):
        """Test masking password parameters"""
        from dsql.utils import mask_sensitive_info

        text = "Connecting with password=secret123 to database"
        result = mask_sensitive_info(text)

        assert result == "Connecting with password=*** to database"
        assert "secret123" not in result

    def test_mask_db_connect_action(self):
        """Test masking DbConnect action tokens"""
        from dsql.utils import mask_sensitive_info

        text = "Action=DbConnectAdminAuthToken&Version=2018-05-10"
        result = mask_sensitive_info(text)

        assert result == "Action=DbConnect***"

    def test_mask_amz_signature(self):
        """Test masking X-Amz-Signature"""
        from dsql.utils import mask_sensitive_info

        text = "X-Amz-Signature=abcdef1234567890"
        result = mask_sensitive_info(text)

        assert result == "X-Amz-Signature=***"
        assert "abcdef1234567890" not in result

    def test_mask_security_token(self):
        """Test masking X-Amz-Security-Token"""
        from dsql.utils import mask_sensitive_info

        text = "X-Amz-Security-Token=FwoGZXIvYXdzEH8aDDkwNjQwNzE4NjQ0NiI"
        result = mask_sensitive_info(text)

        assert result == "X-Amz-Security-Token=***"

    def test_mask_multiple_sensitive_info(self):
        """Test masking multiple sensitive items"""
        from dsql.utils import mask_sensitive_info

        text = "password=secret123&X-Amz-Signature=abc123&Action=DbConnectToken"
        result = mask_sensitive_info(text)

        assert "password=***" in result
        assert "X-Amz-Signature=***" in result
        assert "Action=DbConnect***" in result
        assert "secret123" not in result
        assert "abc123" not in result

    def test_mask_non_string_input(self):
        """Test masking with non-string input (should convert to string)"""
        from dsql.utils import mask_sensitive_info

        result = mask_sensitive_info(12345)

        assert result == "12345"


class TestGetTimestamp:
    """Tests for get_timestamp function"""

    def test_default_format(self):
        """Test timestamp with default format"""
        from dsql.utils import get_timestamp

        result = get_timestamp()

        # Should match format: YYYY-MM-DD HH:MM:SS
        assert len(result) == 19
        assert result[4] == "-"
        assert result[7] == "-"
        assert result[10] == " "
        assert result[13] == ":"
        assert result[16] == ":"

    def test_custom_format(self):
        """Test timestamp with custom format"""
        from dsql.utils import get_timestamp

        result = get_timestamp("%Y-%m-%d")

        # Should match format: YYYY-MM-DD
        assert len(result) == 10
        assert result[4] == "-"
        assert result[7] == "-"


class TestCalculateExecutionTimeMs:
    """Tests for calculate_execution_time_ms function"""

    def test_calculate_execution_time(self):
        """Test calculating execution time in milliseconds"""
        from dsql.utils import calculate_execution_time_ms

        start_time = time.time()
        time.sleep(0.1)  # Sleep for 100ms
        result = calculate_execution_time_ms(start_time)

        # Should be around 100ms (allow some margin)
        assert 90 <= result <= 150


class TestChunkList:
    """Tests for chunk_list function"""

    def test_chunk_list_evenly_divisible(self):
        """Test chunking when list size is evenly divisible by chunk size"""
        from dsql.utils import chunk_list

        items = [1, 2, 3, 4, 5, 6]
        result = list(chunk_list(items, 2))

        assert result == [[1, 2], [3, 4], [5, 6]]

    def test_chunk_list_with_remainder(self):
        """Test chunking when list has remainder"""
        from dsql.utils import chunk_list

        items = [1, 2, 3, 4, 5]
        result = list(chunk_list(items, 2))

        assert result == [[1, 2], [3, 4], [5]]

    def test_chunk_list_single_chunk(self):
        """Test chunking when chunk size is larger than list"""
        from dsql.utils import chunk_list

        items = [1, 2, 3]
        result = list(chunk_list(items, 10))

        assert result == [[1, 2, 3]]
