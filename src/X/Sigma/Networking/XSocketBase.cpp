#include "XSocketBase.h"

#include "../../../BlizzardCore/Include/Blizzard/Config/Platform/NX64.h"
#include "../Unicode.h"
#include "XNetAddress.h"
#include "XSocketBasePrivate.h"










































































void XSocketBase::Close()
{

	if (reinterpret_cast<XSocketBaseInternal *>(m_tOpaque)->m_sock != -1)
	{
		if (closesocket(reinterpret_cast<XSocketBaseInternal *>(m_tOpaque)->m_sock) == -1)
		{
			WSAGetLastError();
		}
		reinterpret_cast<XSocketBaseInternal *>(m_tOpaque)->m_sock = -1;
	}
}





































































































































































































































































































// NON_MATCHING: 108 vs 104 bytes. Ours copies the sendto result to x8 and schedules
// mov w0,wzr before the store; tried if/return and if/else layouts on the DWARF lines.
XSocketBase::Result XSocketBase::SendTo(
	const void * pData,
	uint32 uBytes,
	const XNetAddress & tPeerAddress,
	uint32 & uBytesSent)
{
	int sendResult = sendto(
			reinterpret_cast<XSocketBaseInternal *>(m_tOpaque)->m_sock,
			pData,
		uBytes,
		0,
		reinterpret_cast<const sockaddr *>(&tPeerAddress),
		sizeof(sockaddr));

	Result result;
	if (sendResult != -1)
	{
		uBytesSent = sendResult;
		result = RESULT_SUCCESS;
	}
	else
	{
		uBytesSent = 0;
		result = RESULT_FAILURE;
		if (WSAGetLastError() == WSAEWOULDBLOCK)
		{
			result = RESULT_WOULDBLOCK;
		}
	}

	return result;
}

































































void ReportWinSockError(LPCSTR szMsg, const int32 nReturnVal) {
}
