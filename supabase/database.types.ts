// Generated from the isolated Supabase project jusoor-dev.
// Source of truth: supabase/migrations/20261210000100_jusoor_gateway_foundation.sql
// Regenerate after schema changes; do not add secrets or runtime client configuration here.
export type Json =
  | string
  | number
  | boolean
  | null
  | { [key: string]: Json | undefined }
  | Json[]

export type Database = {
  // Allows to automatically instantiate createClient with right options
  // instead of createClient<Database, { PostgrestVersion: 'XX' }>(URL, KEY)
  __InternalSupabase: {
    PostgrestVersion: "17.1"
  }
  public: {
    Tables: {
      channel_bindings: {
        Row: {
          activated_at: string | null
          activated_by: string | null
          actor_ref_hash: string
          bot_ref: string
          created_at: string
          id: string
          organization_id: string
          platform: string
          revoked_at: string | null
          status: string
          user_id: string
        }
        ComputedFields: never
        Insert: {
          activated_at?: string | null
          activated_by?: string | null
          actor_ref_hash: string
          bot_ref: string
          created_at?: string
          id?: string
          organization_id: string
          platform: string
          revoked_at?: string | null
          status?: string
          user_id: string
        }
        Update: {
          activated_at?: string | null
          activated_by?: string | null
          actor_ref_hash?: string
          bot_ref?: string
          created_at?: string
          id?: string
          organization_id?: string
          platform?: string
          revoked_at?: string | null
          status?: string
          user_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "channel_bindings_membership_fk"
            columns: ["organization_id", "user_id"]
            isOneToOne: false
            referencedRelation: "organization_memberships"
            referencedColumns: ["organization_id", "user_id"]
          },
        ]
      }
      gateway_approval_events: {
        Row: {
          actor_user_id: string
          approval_id: string
          created_at: string
          event_type: string
          id: string
          occurred_at: string
          organization_id: string
        }
        ComputedFields: never
        Insert: {
          actor_user_id: string
          approval_id: string
          created_at?: string
          event_type: string
          id?: string
          occurred_at: string
          organization_id: string
        }
        Update: {
          actor_user_id?: string
          approval_id?: string
          created_at?: string
          event_type?: string
          id?: string
          occurred_at?: string
          organization_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "gateway_approval_events_approval_id_fkey"
            columns: ["approval_id"]
            isOneToOne: false
            referencedRelation: "gateway_approval_requests"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gateway_approval_events_organization_id_fkey"
            columns: ["organization_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      gateway_approval_requests: {
        Row: {
          action: string
          approved_at: string | null
          approver_user_id: string | null
          consumed_at: string | null
          created_at: string
          expires_at: string
          id: string
          intent_digest: string
          organization_id: string
          record_ref: string | null
          requester_user_id: string
          status: string
        }
        ComputedFields: never
        Insert: {
          action: string
          approved_at?: string | null
          approver_user_id?: string | null
          consumed_at?: string | null
          created_at?: string
          expires_at: string
          id?: string
          intent_digest: string
          organization_id: string
          record_ref?: string | null
          requester_user_id: string
          status?: string
        }
        Update: {
          action?: string
          approved_at?: string | null
          approver_user_id?: string | null
          consumed_at?: string | null
          created_at?: string
          expires_at?: string
          id?: string
          intent_digest?: string
          organization_id?: string
          record_ref?: string | null
          requester_user_id?: string
          status?: string
        }
        Relationships: [
          {
            foreignKeyName: "gateway_approval_requests_organization_id_fkey"
            columns: ["organization_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      gateway_execution_events: {
        Row: {
          attempt_number: number
          error_code: string | null
          event_type: string
          execution_id: string
          id: string
          occurred_at: string
          organization_id: string
        }
        ComputedFields: never
        Insert: {
          attempt_number: number
          error_code?: string | null
          event_type: string
          execution_id: string
          id?: string
          occurred_at: string
          organization_id: string
        }
        Update: {
          attempt_number?: number
          error_code?: string | null
          event_type?: string
          execution_id?: string
          id?: string
          occurred_at?: string
          organization_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "gateway_execution_events_execution_id_fkey"
            columns: ["execution_id"]
            isOneToOne: false
            referencedRelation: "gateway_execution_outbox"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gateway_execution_events_organization_id_fkey"
            columns: ["organization_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      gateway_execution_outbox: {
        Row: {
          action: string
          approval_id: string
          attempt_count: number
          created_at: string
          error_code: string | null
          finished_at: string | null
          id: string
          idempotency_key: string
          intent_digest: string
          lease_expires_at: string | null
          lease_token: string | null
          organization_id: string
          record_ref: string | null
          requester_user_id: string
          result_ref: string | null
          status: string
          updated_at: string
        }
        ComputedFields: never
        Insert: {
          action: string
          approval_id: string
          attempt_count?: number
          created_at?: string
          error_code?: string | null
          finished_at?: string | null
          id?: string
          idempotency_key: string
          intent_digest: string
          lease_expires_at?: string | null
          lease_token?: string | null
          organization_id: string
          record_ref?: string | null
          requester_user_id: string
          result_ref?: string | null
          status?: string
          updated_at?: string
        }
        Update: {
          action?: string
          approval_id?: string
          attempt_count?: number
          created_at?: string
          error_code?: string | null
          finished_at?: string | null
          id?: string
          idempotency_key?: string
          intent_digest?: string
          lease_expires_at?: string | null
          lease_token?: string | null
          organization_id?: string
          record_ref?: string | null
          requester_user_id?: string
          result_ref?: string | null
          status?: string
          updated_at?: string
        }
        Relationships: [
          {
            foreignKeyName: "gateway_execution_outbox_approval_id_fkey"
            columns: ["approval_id"]
            isOneToOne: true
            referencedRelation: "gateway_approval_requests"
            referencedColumns: ["id"]
          },
          {
            foreignKeyName: "gateway_execution_outbox_organization_id_fkey"
            columns: ["organization_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      identity_lifecycle_audit: {
        Row: {
          action: string
          actor_user_id: string
          created_at: string
          event_ref: string
          id: string
          occurred_at: string
          organization_id: string
          reason_code: string | null
          resource_ref: string
          target_user_id: string
        }
        ComputedFields: never
        Insert: {
          action: string
          actor_user_id: string
          created_at?: string
          event_ref: string
          id?: string
          occurred_at: string
          organization_id: string
          reason_code?: string | null
          resource_ref: string
          target_user_id: string
        }
        Update: {
          action?: string
          actor_user_id?: string
          created_at?: string
          event_ref?: string
          id?: string
          occurred_at?: string
          organization_id?: string
          reason_code?: string | null
          resource_ref?: string
          target_user_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "identity_lifecycle_audit_organization_id_fkey"
            columns: ["organization_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      organization_memberships: {
        Row: {
          approved_at: string | null
          approved_by: string | null
          created_at: string
          created_by: string | null
          id: string
          organization_id: string
          role: string
          status: string
          updated_at: string
          user_id: string
        }
        ComputedFields: never
        Insert: {
          approved_at?: string | null
          approved_by?: string | null
          created_at?: string
          created_by?: string | null
          id?: string
          organization_id: string
          role: string
          status?: string
          updated_at?: string
          user_id: string
        }
        Update: {
          approved_at?: string | null
          approved_by?: string | null
          created_at?: string
          created_by?: string | null
          id?: string
          organization_id?: string
          role?: string
          status?: string
          updated_at?: string
          user_id?: string
        }
        Relationships: [
          {
            foreignKeyName: "organization_memberships_organization_id_fkey"
            columns: ["organization_id"]
            isOneToOne: false
            referencedRelation: "organizations"
            referencedColumns: ["id"]
          },
        ]
      }
      organizations: {
        Row: {
          created_at: string
          id: string
          name: string
          status: string
          updated_at: string
        }
        ComputedFields: never
        Insert: {
          created_at?: string
          id?: string
          name: string
          status?: string
          updated_at?: string
        }
        Update: {
          created_at?: string
          id?: string
          name?: string
          status?: string
          updated_at?: string
        }
        Relationships: []
      }
    }
    Views: {
      [_ in never]: never
    }
    Functions: {
      [_ in never]: never
    }
    Enums: {
      [_ in never]: never
    }
    CompositeTypes: {
      [_ in never]: never
    }
  }
}

type DatabaseWithoutInternals = Omit<Database, "__InternalSupabase">

type DefaultSchema = DatabaseWithoutInternals[Extract<keyof Database, "public">]

export type Tables<
  DefaultSchemaTableNameOrOptions extends
    | keyof (DefaultSchema["Tables"] & DefaultSchema["Views"])
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
        DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? (DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"] &
      DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Views"])[TableName] extends {
      Row: infer R
    }
    ? R
    : never
  : DefaultSchemaTableNameOrOptions extends keyof (DefaultSchema["Tables"] &
        DefaultSchema["Views"])
    ? (DefaultSchema["Tables"] &
        DefaultSchema["Views"])[DefaultSchemaTableNameOrOptions] extends {
        Row: infer R
      }
      ? R
      : never
    : never

export type TablesInsert<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Insert: infer I
    }
    ? I
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Insert: infer I
      }
      ? I
      : never
    : never

export type TablesUpdate<
  DefaultSchemaTableNameOrOptions extends
    | keyof DefaultSchema["Tables"]
    | { schema: keyof DatabaseWithoutInternals },
  TableName extends (DefaultSchemaTableNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"]
    : never) = never,
> = DefaultSchemaTableNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaTableNameOrOptions["schema"]]["Tables"][TableName] extends {
      Update: infer U
    }
    ? U
    : never
  : DefaultSchemaTableNameOrOptions extends keyof DefaultSchema["Tables"]
    ? DefaultSchema["Tables"][DefaultSchemaTableNameOrOptions] extends {
        Update: infer U
      }
      ? U
      : never
    : never

export type Enums<
  DefaultSchemaEnumNameOrOptions extends
    | keyof DefaultSchema["Enums"]
    | { schema: keyof DatabaseWithoutInternals },
  EnumName extends (DefaultSchemaEnumNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"]
    : never) = never,
> = DefaultSchemaEnumNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[DefaultSchemaEnumNameOrOptions["schema"]]["Enums"][EnumName]
  : DefaultSchemaEnumNameOrOptions extends keyof DefaultSchema["Enums"]
    ? DefaultSchema["Enums"][DefaultSchemaEnumNameOrOptions]
    : never

export type CompositeTypes<
  PublicCompositeTypeNameOrOptions extends
    | keyof DefaultSchema["CompositeTypes"]
    | { schema: keyof DatabaseWithoutInternals },
  CompositeTypeName extends (PublicCompositeTypeNameOrOptions extends {
    schema: keyof DatabaseWithoutInternals
  }
    ? keyof DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"]
    : never) = never,
> = PublicCompositeTypeNameOrOptions extends {
  schema: keyof DatabaseWithoutInternals
}
  ? DatabaseWithoutInternals[PublicCompositeTypeNameOrOptions["schema"]]["CompositeTypes"][CompositeTypeName]
  : PublicCompositeTypeNameOrOptions extends keyof DefaultSchema["CompositeTypes"]
    ? DefaultSchema["CompositeTypes"][PublicCompositeTypeNameOrOptions]
    : never

export const Constants = {
  public: {
    Enums: {},
  },
} as const
