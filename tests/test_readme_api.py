import unittest
from unittest.mock import call, patch

import requests

from update_readme import fetch_search_page


def response(status, **headers):
    result = requests.Response()
    result.status_code = status
    result.headers.update(headers)
    result._content = b'{"data": {}}'
    return result


@patch("update_readme.time.sleep")
@patch("update_readme.requests.post")
class SearchTests(unittest.TestCase):
    def test_retry_same_page(self, post, sleep):
        post.side_effect = [
            requests.Timeout(),
            requests.ConnectionError(),
            response(503),
            response(200),
        ]
        self.assertEqual(fetch_search_page("query", {"after": "cursor"}), {"data": {}})
        self.assertEqual(sleep.call_args_list, [call(2), call(4), call(8)])
        self.assertEqual(post.call_args.kwargs["timeout"], (10, 30))
        self.assertEqual(post.call_args_list, [post.call_args] * 4)

    def test_auth_errors(self, post, sleep):
        for status in (401, 403):
            post.return_value = response(status)
            with self.assertRaises(requests.HTTPError):
                fetch_search_page("query", {})
        self.assertEqual(post.call_count, 2)
        sleep.assert_not_called()

    def test_rate_limit(self, post, sleep):
        post.side_effect = [response(429, **{"Retry-After": "12"}), response(200)]
        fetch_search_page("query", {})
        sleep.assert_called_once_with(12)

    def test_graphql_limit_with_http_success(self, post, sleep):
        limited = response(200, **{"Retry-After": "5"})
        limited._content = b'{"errors": [{"type": "RATE_LIMITED"}]}'
        post.side_effect = [limited, response(200)]
        self.assertEqual(fetch_search_page("query", {}), {"data": {}})
        sleep.assert_called_once_with(5)

    def test_long_wait(self, post, sleep):
        post.return_value = response(
            403, **{"X-RateLimit-Remaining": "0", "X-RateLimit-Reset": "9999999999"}
        )
        with self.assertRaises(RuntimeError):
            fetch_search_page("query", {})
        sleep.assert_not_called()

    def test_exhausted(self, post, sleep):
        post.return_value = response(502)
        with self.assertRaises(requests.HTTPError):
            fetch_search_page("query", {})
        self.assertEqual(post.call_count, 4)
        self.assertEqual(sleep.call_count, 3)
