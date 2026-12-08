import { api, upload } from "./client"
import type { Company } from "./types"

type Progress = (fraction: number) => void

export const companiesApi = {
  list: () => api<Company[]>("/companies/"),

  create: (
    data: { name: string; description: string; file: File },
    onProgress?: Progress
  ) => {
    const form = new FormData()
    form.append("name", data.name)
    form.append("description", data.description)
    form.append("file", data.file)
    return upload<Company>("/companies/", form, onProgress)
  },

  update: (id: number, data: { name: string; description: string }) =>
    api<Company>(`/companies/${id}/`, { method: "PATCH", body: data }),

  uploadGuidelines: (id: number, file: File, onProgress?: Progress) => {
    const form = new FormData()
    form.append("file", file)
    return upload<Company>(`/companies/${id}/guidelines/`, form, onProgress)
  },
}
