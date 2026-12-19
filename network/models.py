from django.db import models
from django.db.models import F, Q
from django.utils import timezone


class Node(models.Model):
    """A server in the network. ``name`` is the public, unique identifier."""

    name = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "node"

    def __str__(self) -> str:
        return self.name


class Edge(models.Model):
    """A directed connection ``source -> destination`` with a latency weight."""

    source = models.ForeignKey(Node, on_delete=models.CASCADE, related_name="outgoing_edges")
    destination = models.ForeignKey(Node, on_delete=models.CASCADE, related_name="incoming_edges")
    latency = models.DecimalField(max_digits=12, decimal_places=3)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "edge"
        constraints = [
            models.UniqueConstraint(fields=["source", "destination"], name="uniq_edge_pair"),
            models.CheckConstraint(condition=Q(latency__gt=0), name="edge_latency_positive"),
            models.CheckConstraint(condition=~Q(source=F("destination")), name="edge_no_self_loop"),
        ]
        indexes = [models.Index(fields=["destination"], name="edge_destination_idx")]

    def __str__(self) -> str:
        return f"{self.source_id}->{self.destination_id} ({self.latency})"


class RouteHistory(models.Model):
    """Immutable snapshot of a route query.

    Deliberately has NO foreign keys: names and the path are copied as values so the
    record survives deletion of nodes and edges.
    """

    class Status(models.TextChoices):
        FOUND = "FOUND", "Found"
        NO_PATH = "NO_PATH", "No path"

    source_name = models.CharField(max_length=64)
    destination_name = models.CharField(max_length=64)
    status = models.CharField(max_length=16, choices=Status.choices)
    total_latency = models.DecimalField(max_digits=14, decimal_places=3, null=True)
    path = models.JSONField(null=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        db_table = "route_history"
        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(status="FOUND", path__isnull=False, total_latency__isnull=False)
                    | Q(status="NO_PATH", path__isnull=True, total_latency__isnull=True)
                ),
                name="route_history_status_consistent",
            )
        ]
        indexes = [
            models.Index(
                fields=["source_name", "destination_name", "-created_at"],
                name="route_hist_pair_time_idx",
            ),
            models.Index(fields=["-created_at"], name="route_hist_time_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.source_name}->{self.destination_name} [{self.status}]"
