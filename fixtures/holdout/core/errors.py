class PlannerError(Exception):
    code = 400

    def as_dict(self):
        return {"error": str(self), "code": self.code}


class NotFound(PlannerError):
    code = 404


def not_found(kind, key):
    return NotFound(f"{kind} {key} does not exist")
