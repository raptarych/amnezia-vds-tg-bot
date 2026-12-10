from http import HTTPStatus
from typing import Any, Optional, Union

import httpx

from ... import errors
from ...client import AuthenticatedClient, Client
from ...models.access_action import AccessAction
from ...models.access_view import AccessView
from ...models.http_validation_error import HTTPValidationError
from ...types import Response, Unset


def _get_kwargs(
    access_id: str,
    *,
    body: AccessAction,
    x_api_secret: Union[Unset, str] = "",
) -> dict[str, Any]:
    headers: dict[str, Any] = {}
    if not isinstance(x_api_secret, Unset):
        headers["X-API-Secret"] = x_api_secret

    _kwargs: dict[str, Any] = {
        "method": "post",
        "url": "/telemost/accesses/{access_id}/actions".format(
            access_id=access_id,
        ),
    }

    _body = body.to_dict()

    _kwargs["json"] = _body
    headers["Content-Type"] = "application/json"

    _kwargs["headers"] = headers
    return _kwargs


def _parse_response(
    *, client: Union[AuthenticatedClient, Client], response: httpx.Response
) -> Optional[Union[AccessView, HTTPValidationError]]:
    if response.status_code == 202:
        response_202 = AccessView.from_dict(response.json())

        return response_202
    if response.status_code == 422:
        response_422 = HTTPValidationError.from_dict(response.json())

        return response_422
    if client.raise_on_unexpected_status:
        raise errors.UnexpectedStatus(response.status_code, response.content)
    else:
        return None


def _build_response(
    *, client: Union[AuthenticatedClient, Client], response: httpx.Response
) -> Response[Union[AccessView, HTTPValidationError]]:
    return Response(
        status_code=HTTPStatus(response.status_code),
        content=response.content,
        headers=response.headers,
        parsed=_parse_response(client=client, response=response),
    )


def sync_detailed(
    access_id: str,
    *,
    client: Union[AuthenticatedClient, Client],
    body: AccessAction,
    x_api_secret: Union[Unset, str] = "",
) -> Response[Union[AccessView, HTTPValidationError]]:
    """Act

    Args:
        access_id (str):
        x_api_secret (Union[Unset, str]):  Default: ''.
        body (AccessAction):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[Union[AccessView, HTTPValidationError]]
    """

    kwargs = _get_kwargs(
        access_id=access_id,
        body=body,
        x_api_secret=x_api_secret,
    )

    response = client.get_httpx_client().request(
        **kwargs,
    )

    return _build_response(client=client, response=response)


def sync(
    access_id: str,
    *,
    client: Union[AuthenticatedClient, Client],
    body: AccessAction,
    x_api_secret: Union[Unset, str] = "",
) -> Optional[Union[AccessView, HTTPValidationError]]:
    """Act

    Args:
        access_id (str):
        x_api_secret (Union[Unset, str]):  Default: ''.
        body (AccessAction):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Union[AccessView, HTTPValidationError]
    """

    return sync_detailed(
        access_id=access_id,
        client=client,
        body=body,
        x_api_secret=x_api_secret,
    ).parsed


async def asyncio_detailed(
    access_id: str,
    *,
    client: Union[AuthenticatedClient, Client],
    body: AccessAction,
    x_api_secret: Union[Unset, str] = "",
) -> Response[Union[AccessView, HTTPValidationError]]:
    """Act

    Args:
        access_id (str):
        x_api_secret (Union[Unset, str]):  Default: ''.
        body (AccessAction):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Response[Union[AccessView, HTTPValidationError]]
    """

    kwargs = _get_kwargs(
        access_id=access_id,
        body=body,
        x_api_secret=x_api_secret,
    )

    response = await client.get_async_httpx_client().request(**kwargs)

    return _build_response(client=client, response=response)


async def asyncio(
    access_id: str,
    *,
    client: Union[AuthenticatedClient, Client],
    body: AccessAction,
    x_api_secret: Union[Unset, str] = "",
) -> Optional[Union[AccessView, HTTPValidationError]]:
    """Act

    Args:
        access_id (str):
        x_api_secret (Union[Unset, str]):  Default: ''.
        body (AccessAction):

    Raises:
        errors.UnexpectedStatus: If the server returns an undocumented status code and Client.raise_on_unexpected_status is True.
        httpx.TimeoutException: If the request takes longer than Client.timeout.

    Returns:
        Union[AccessView, HTTPValidationError]
    """

    return (
        await asyncio_detailed(
            access_id=access_id,
            client=client,
            body=body,
            x_api_secret=x_api_secret,
        )
    ).parsed
