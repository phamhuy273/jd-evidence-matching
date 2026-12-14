"""CLI for a designated reviewer with access to the interview worker."""
import argparse
from engine.infrastructure import postgres
from .experience import STACKS, PATTERNS, tag_for, compatible, publish


def main():
    parser=argparse.ArgumentParser(description="Approve a catalog pattern after technical review")
    parser.add_argument("--skill",required=True)
    parser.add_argument("--stack",choices=STACKS,required=True)
    parser.add_argument("--pattern",choices=PATTERNS,required=True)
    parser.add_argument("--reviewed-anonymous",action="store_true",required=True)
    args=parser.parse_args()
    tag=tag_for(args.skill)
    if not compatible(tag,args.pattern):
        parser.error("Unknown skill or incompatible pattern")
    with postgres.connect() as db, db.cursor() as cur:
        publish(cur,tag,args.stack,args.pattern,lead=True)


if __name__=="__main__":
    main()
