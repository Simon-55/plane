# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Third party imports
from rest_framework import serializers

# Module imports
from .base import BaseSerializer
from plane.db.models import Page, ProjectPage
from plane.utils.content_validator import validate_html_content


class PageSerializer(BaseSerializer):
    """
    Comprehensive page serializer for public API responses.

    Provides complete page data including HTML content, access control,
    hierarchy, and project associations for documentation workflows.
    """

    projects = serializers.PrimaryKeyRelatedField(many=True, read_only=True)

    class Meta:
        model = Page
        fields = [
            "id",
            "name",
            "description_html",
            "description_stripped",
            "access",
            "color",
            "is_locked",
            "archived_at",
            "parent",
            "view_props",
            "logo_props",
            "owned_by",
            "workspace",
            "projects",
            "external_id",
            "external_source",
            "created_at",
            "updated_at",
            "created_by",
            "updated_by",
        ]
        read_only_fields = fields


class PageCreateSerializer(BaseSerializer):
    """
    Serializer for creating pages with HTML content sanitization.

    Handles page creation including project association and
    content validation for documentation workflows.
    """

    class Meta:
        model = Page
        fields = [
            "name",
            "description_html",
            "access",
            "color",
            "is_locked",
            "parent",
            "view_props",
            "logo_props",
            "external_id",
            "external_source",
        ]
        read_only_fields = [
            "id",
            "workspace",
            "owned_by",
            "created_by",
            "updated_by",
            "created_at",
            "updated_at",
            "deleted_at",
        ]

    def validate_description_html(self, value):
        if not value:
            return value
        is_valid, error_message, sanitized_html = validate_html_content(value)
        if not is_valid:
            raise serializers.ValidationError(error_message)
        return sanitized_html if sanitized_html is not None else value

    def validate_parent(self, value):
        if value is None:
            return value
        project_id = self.context.get("project_id")
        if not Page.objects.filter(
            pk=value.id,
            projects__id=project_id,
            project_pages__deleted_at__isnull=True,
        ).exists():
            raise serializers.ValidationError("Parent page does not exist in the project")
        if self.instance and value.id == self.instance.id:
            raise serializers.ValidationError("Page cannot be a parent of itself")
        return value

    def create(self, validated_data):
        project_id = self.context["project_id"]
        workspace_id = self.context["workspace_id"]
        owned_by_id = self.context["owned_by_id"]

        # Create the page
        page = Page.objects.create(
            **validated_data,
            owned_by_id=owned_by_id,
            workspace_id=workspace_id,
        )

        # Create the project page
        ProjectPage.objects.create(
            workspace_id=page.workspace_id,
            project_id=project_id,
            page_id=page.id,
            created_by_id=page.created_by_id,
            updated_by_id=page.updated_by_id,
        )
        return page


class PageUpdateSerializer(PageCreateSerializer):
    """
    Serializer for updating pages with content synchronization.

    Resets the collaborative binary description when HTML content is
    updated so the live editor rebuilds the document from the new HTML.
    """

    class Meta(PageCreateSerializer.Meta):
        model = Page
        fields = PageCreateSerializer.Meta.fields
        read_only_fields = PageCreateSerializer.Meta.read_only_fields

    def update(self, instance, validated_data):
        # The rich text editor treats description_binary as the source of
        # truth; clearing it forces regeneration from the updated HTML
        if "description_html" in validated_data:
            instance.description_binary = None
            instance.description_json = {}
        return super().update(instance, validated_data)
