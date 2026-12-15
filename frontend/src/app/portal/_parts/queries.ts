"use client";

import { useRouter } from "next/navigation";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useAuth } from "@/components/providers";
import { api } from "@/lib/api";
import type {
  Application,
  ApplicationCategory,
  Notification,
  Paginated,
  Profile,
  Program,
  StudentApplication,
  Survey,
} from "@/lib/types";

/* electronic application status groups */
export const APP_ACTIVE = ["submitted", "in_review", "needs_info"];
export const APP_DECIDED = ["approved", "rejected", "completed"];
export const APP_CLOSED = ["rejected", "completed", "withdrawn"];

export const isStatus = (value: string | null | undefined, ...list: string[]) =>
  list.includes((value || "").toLowerCase());

/** The portal shell renders pages for unapproved students too (so the
 *  pending page works) before redirecting; their API calls would 403. */
export function useApproved() {
  const { user } = useAuth();
  return user?.account_status === "approved";
}

export function useMe() {
  const enabled = useApproved();
  return useQuery({
    enabled,
    queryKey: ["me"],
    queryFn: () => api<{ data: Profile }>("/me/"),
    select: (result) => result.data,
  });
}

export function useCategories() {
  const enabled = useApproved();
  return useQuery({
    enabled,
    queryKey: ["application-categories"],
    queryFn: () =>
      api<{ data: ApplicationCategory[] }>("/application-categories/"),
    staleTime: 10 * 60_000,
    select: (result) => result.data,
  });
}

export function useStudentApplications() {
  const enabled = useApproved();
  return useQuery({
    enabled,
    queryKey: ["student-applications"],
    queryFn: () =>
      api<Paginated<StudentApplication>>("/me/applications/?limit=100"),
  });
}

export function useProgramApplications() {
  const enabled = useApproved();
  return useQuery({
    enabled,
    queryKey: ["program-applications"],
    queryFn: () =>
      api<Paginated<Application>>("/me/program-applications/?limit=100"),
  });
}

export function usePrograms() {
  const enabled = useApproved();
  return useQuery({
    enabled,
    queryKey: ["portal-programs"],
    queryFn: () => api<Paginated<Program>>("/programs/?limit=100"),
  });
}

export function useSurveys() {
  const enabled = useApproved();
  return useQuery({
    enabled,
    queryKey: ["surveys"],
    queryFn: () => api<{ data: Survey[] }>("/surveys/"),
  });
}

export function useLatestNotifications(limit = 5) {
  const enabled = useApproved();
  return useQuery({
    enabled,
    queryKey: ["notifications", "latest", limit],
    queryFn: () =>
      api<Paginated<Notification>>(`/notifications/?limit=${limit}`),
  });
}

/** Create a program application draft and open it. */
export function useStartProgramApplication() {
  const router = useRouter();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (programId: number) =>
      api<{ data: Application }>("/me/program-applications/", {
        method: "POST",
        body: JSON.stringify({ program_id: programId }),
      }),
    onSuccess: (result) => {
      void qc.invalidateQueries({ queryKey: ["program-applications"] });
      void qc.invalidateQueries({ queryKey: ["portal-programs"] });
      router.push(`/portal/programs/applications/${result.data.id}`);
    },
  });
}
