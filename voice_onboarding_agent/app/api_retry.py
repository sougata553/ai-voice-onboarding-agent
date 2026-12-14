
import logging
import time
import urllib.error
import urllib.request


logger = logging.getLogger("voice-onboarding")


RETRYABLE_CODES = {
    408, 429, 500, 502, 503, 504
}


def request_with_retry(
    request,
    max_attempts=3,
    timeout=15,
):

    if max_attempts < 1:
        raise ValueError(
            "At least one attempt is required"
        )

    for attempt in range(max_attempts):

        try:

            with urllib.request.urlopen(
                request,
                timeout=timeout,
            ) as response:

                return response.read()

        except urllib.error.HTTPError as error:

            if error.code not in RETRYABLE_CODES:
                raise

            if attempt == max_attempts - 1:
                raise

            delay = 2 ** attempt

            retry_after = error.headers.get(
                "Retry-After"
            )

            if retry_after:
                try:
                    delay = max(
                        delay,
                        float(retry_after)
                    )
                except ValueError:
                    pass

            if delay > 10:
                raise

            logger.warning(
                "Temporary API error %s. "
                "Retrying after %s seconds.",
                error.code,
                delay,
            )

        except (
            urllib.error.URLError,
            TimeoutError,
            ConnectionError,
        ):

            if attempt == max_attempts - 1:
                raise

            delay = 2 ** attempt

            logger.warning(
                "Network error. Retrying."
            )

        time.sleep(delay)
