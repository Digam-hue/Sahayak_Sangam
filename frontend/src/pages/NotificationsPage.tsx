import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useTranslation } from "react-i18next";
import { Bell, CheckCheck } from "lucide-react";
import {
  fetchNotifications,
  markAllNotificationsRead,
  markNotificationRead,
} from "../api/ops";

export function NotificationsPage() {
  const { t } = useTranslation();
  const queryClient = useQueryClient();

  const notifQuery = useQuery({
    queryKey: ["notifications"],
    queryFn: fetchNotifications,
    refetchInterval: 10000,
  });

  const readMut = useMutation({
    mutationFn: markNotificationRead,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  const readAllMut = useMutation({
    mutationFn: markAllNotificationsRead,
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["notifications"] }),
  });

  return (
    <div className="space-y-5">
      <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-5 flex items-center justify-between gap-4">
        <div className="flex items-center gap-2.5">
          <Bell className="w-5 h-5 text-[#087F70]" aria-hidden="true" />
          <div>
            <h1 className="font-heading text-[22px] font-bold text-[#132F3B]">{t("notifications")}</h1>
            <p className="text-[13px] text-[#52646B]">
              Unread: {notifQuery.data?.unread_count ?? 0}
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={() => readAllMut.mutate()}
          className="inline-flex items-center gap-1.5 px-3.5 h-10 border border-[#D3DBD7] bg-white rounded-[10px] text-[13px] font-semibold hover:bg-[#F7F8F4]"
        >
          <CheckCheck className="w-4 h-4 text-[#087F70]" />
          Mark all read
        </button>
      </div>

      <div className="space-y-3">
        {notifQuery.data?.items.length === 0 && (
          <div className="bg-white border border-[#DDE3DF] rounded-[16px] p-6 text-[14px] text-[#52646B]">
            No notifications yet.
          </div>
        )}
        {notifQuery.data?.items.map((n) => (
          <article
            key={n.id}
            className={`border rounded-[16px] p-4 flex items-start justify-between gap-4 ${
              n.is_read ? "bg-white border-[#DDE3DF]" : "bg-[#D9EEE5]/45 border-[#087F70]/30"
            }`}
          >
            <div className="space-y-1 text-xs">
              <div className="flex items-center gap-2">
                <span className="px-2 py-0.5 rounded bg-[#132F3B] text-white font-semibold">
                  {n.priority}
                </span>
                <span className="text-[#52646B]">
                  {n.channel} · {n.delivery_status}
                </span>
                <span className="text-[#8E9E99]">
                  {new Date(n.created_at).toLocaleString()}
                </span>
              </div>
              <p className="text-[14px] font-semibold text-[#132F3B]">
                {t(n.title_key, n.body_params)}
              </p>
            </div>
            {!n.is_read && (
              <button
                type="button"
                onClick={() => readMut.mutate(n.id)}
                className="px-3 py-1.5 bg-[#087F70] text-white rounded-lg text-xs font-semibold shrink-0"
              >
                Mark read
              </button>
            )}
          </article>
        ))}
      </div>
    </div>
  );
}
