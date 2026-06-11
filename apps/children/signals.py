from django.db.models.signals import post_save, m2m_changed
from django.dispatch import receiver


def _update_score(child):
    from apps.children.services import compute_priority_score
    from apps.children.models import Child
    score, _ = compute_priority_score(child)
    # Use queryset update to avoid re-triggering post_save
    Child.objects.filter(pk=child.pk).update(priority_score=score)


@receiver(post_save, sender='children.Child')
def child_post_save(sender, instance, **kwargs):
    _update_score(instance)


@receiver(m2m_changed, sender='children.Child_needs')
def child_needs_changed(sender, instance, **kwargs):
    if kwargs.get('action') in ('post_add', 'post_remove', 'post_clear'):
        _update_score(instance)
