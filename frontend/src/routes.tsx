// Every page in the app. Adding a page is one entry here (the navbar reads
// this list); removing one is deleting its entry and its features/ folder.
// fullBleed pages lay out the area under the header themselves (Chat has
// its own sidebar); the others sit in the centred page column.
import { Building2, History, MessageSquare } from "lucide-react"

import { ChatPage } from "@/features/chat/ChatPage"
import { CompaniesPage } from "@/features/companies/CompaniesPage"
import { HistoryPage } from "@/features/history/HistoryPage"

export const pages = [
  {
    path: "/chat",
    label: "Chat",
    icon: MessageSquare,
    element: <ChatPage />,
    fullBleed: true,
  },
  {
    path: "/history",
    label: "History",
    icon: History,
    element: <HistoryPage />,
  },
  {
    path: "/companies",
    label: "Companies",
    icon: Building2,
    element: <CompaniesPage />,
  },
]
