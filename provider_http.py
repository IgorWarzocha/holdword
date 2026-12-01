import json
from urllib.request import HTTPRedirectHandler, Request, build_opener


class _RejectRedirects(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        # Credentials and uploaded audio belong only at the selected endpoint.
        return None


def open_response(request: Request):
    return build_opener(_RejectRedirects()).open(request, timeout=60)


def read_response(request: Request) -> object:
    with open_response(request) as response:
        return json.loads(response.read())
