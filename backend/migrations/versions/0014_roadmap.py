"""roadmap: topics become ordered, measured study units with progress and chapter memory; exams get planning fields;
users get roadmap preferences and state. The old planner's open tasks are removed: the roadmap never writes dated tasks.

Revision ID: 0014
Revises: 0013
"""
from alembic import op
import sqlalchemy as sa


revision = '0014'
down_revision = '0013'
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table('topics', schema=None) as batch_op:
        batch_op.add_column(sa.Column('position', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('kind', sa.String(12), nullable=False, server_default='theory'))
        batch_op.add_column(sa.Column('size', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('size_unit', sa.String(12), nullable=True))
        batch_op.add_column(sa.Column('page_from', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('importance', sa.String(8), nullable=False, server_default='normal'))
        batch_op.add_column(sa.Column('mode', sa.String(8), nullable=False, server_default='full'))
        batch_op.add_column(sa.Column('progress', sa.Float(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('first_pass_done_at', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('mem_s', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('mem_d', sa.Float(), nullable=True))
        batch_op.add_column(sa.Column('last_recall_at', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('good_streak', sa.Integer(), nullable=False, server_default='0'))
        batch_op.add_column(sa.Column('weak_until', sa.Date(), nullable=True))
    with op.batch_alter_table('exams', schema=None) as batch_op:
        batch_op.add_column(sa.Column('exam_type', sa.String(16), nullable=False, server_default='oral'))
        batch_op.add_column(sa.Column('priority', sa.Integer(), nullable=False, server_default='2'))
        batch_op.add_column(sa.Column('alt_dates', sa.JSON(), nullable=False, server_default='[]'))
        batch_op.add_column(sa.Column('plan_start', sa.Date(), nullable=True))
        batch_op.add_column(sa.Column('final_days', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('plan_buffer', sa.Float(), nullable=True))
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.add_column(sa.Column('plan_prefs', sa.JSON(), nullable=True))
        batch_op.add_column(sa.Column('plan_state', sa.JSON(), nullable=True))

    # Course order = creation order. Topics already studied: first pass done, memory from the old mastery
    # (1 studied → S 2.31 days, 2 reviewed → 10, 3 solid → 30; difficulty 4 / 5.5 / 7 from the topic's difficulty).
    op.execute("UPDATE topics SET position = id")
    op.execute("""UPDATE topics SET progress = 1, first_pass_done_at = CURRENT_DATE, last_recall_at = CURRENT_DATE,
                  mem_s = CASE mastery WHEN 1 THEN 2.31 WHEN 2 THEN 10 ELSE 30 END,
                  mem_d = CASE difficulty WHEN 1 THEN 4 WHEN 3 THEN 7 ELSE 5.5 END,
                  good_streak = CASE mastery WHEN 1 THEN 0 WHEN 2 THEN 1 ELSE 3 END
                  WHERE mastery >= 1""")
    # The old planner's open tasks (study/review/final on fixed dates): the roadmap replaces them. Done ones stay as history.
    op.execute("DELETE FROM tasks WHERE status != 'done' AND description LIKE 'Piano d''esame%'")


def downgrade() -> None:
    with op.batch_alter_table('users', schema=None) as batch_op:
        batch_op.drop_column('plan_state')
        batch_op.drop_column('plan_prefs')
    with op.batch_alter_table('exams', schema=None) as batch_op:
        for column in ('plan_buffer', 'final_days', 'plan_start', 'alt_dates', 'priority', 'exam_type'):
            batch_op.drop_column(column)
    with op.batch_alter_table('topics', schema=None) as batch_op:
        for column in ('weak_until', 'good_streak', 'last_recall_at', 'mem_d', 'mem_s', 'first_pass_done_at', 'progress',
                       'mode', 'importance', 'page_from', 'size_unit', 'size', 'kind', 'position'):
            batch_op.drop_column(column)
