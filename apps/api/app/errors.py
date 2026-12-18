"""Error seragam: {"error": {"code", "message", "request_id"}}."""


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str):
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def not_found(what: str = "Data") -> ApiError:
    return ApiError(404, "not_found", f"{what} tidak ditemukan.")


def unauthorized() -> ApiError:
    return ApiError(401, "not_authenticated", "Silakan masuk terlebih dahulu.")


def quota_exceeded(message: str = "Kuota bulan ini habis.") -> ApiError:
    return ApiError(429, "quota_exceeded", message)


def rate_limited() -> ApiError:
    return ApiError(429, "rate_limited", "Terlalu banyak permintaan. Coba lagi sebentar lagi.")
