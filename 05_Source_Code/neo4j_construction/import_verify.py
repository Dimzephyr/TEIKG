"""Create or verify an isolated Neo4j Community 5.26.x database using the release Cypher files."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path

import jpype


def statements(path):
    text = '\n'.join(line for line in path.read_text(encoding='utf-8-sig').splitlines()
                     if not line.lstrip().startswith('//'))
    return [q.strip() for q in re.split(r';\s*(?:\r?\n|$)', text) if q.strip()]


def verify_files(directory, schema):
    for kind in ('nodes', 'relationships'):
        for meta in schema[kind].values():
            digest = hashlib.sha256()
            with (directory / meta['file']).open('rb') as handle:
                for chunk in iter(lambda: handle.read(1 << 20), b''):
                    digest.update(chunk)
            if digest.hexdigest() != meta['sha256']:
                raise ValueError(f"Checksum mismatch for {meta['file']}")


def start_java(neo4j_home, java_home):
    libraries = neo4j_home / 'lib'
    if not list(libraries.glob('neo4j-kernel-5.26.*.jar')):
        raise ValueError('Neo4j Community 5.26.x is required.')
    if java_home:
        jvms = [java_home / n for n in ('bin/server/jvm.dll','lib/server/libjvm.so','lib/server/libjvm.dylib')]
        jvm = next((str(p) for p in jvms if p.is_file()), None)
        if jvm is None:
            raise ValueError('The Java home has no JVM library.')
    else:
        jvm = jpype.getDefaultJVMPath()
    jpype.startJVM(jvm, '-Xmx2g', '--add-opens=java.base/java.nio=ALL-UNNAMED',
                   '--add-opens=java.base/java.lang=ALL-UNNAMED',
                   '--add-exports=java.base/sun.nio.ch=ALL-UNNAMED',
                   classpath=[str(libraries/'*')], convertStrings=True)


def verify_database(db, directory):
    checks = []
    for query in statements(directory/'verify_graph.cypher'):
        with db.beginTx() as tx:
            rows = tx.execute(query)
            if not rows.hasNext():
                raise ValueError('No validation result for '+query)
            result = rows.next()
            row = {'test':str(result.get('test')), 'observed':int(result.get('observed')),
                   'expected':int(result.get('expected'))}
            if rows.hasNext() or row['observed'] != row['expected']:
                raise ValueError(str(row))
            rows.close()
            tx.commit()
            checks.append(row)
    return checks


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    code_path = Path(__file__).resolve()
    parser.add_argument('--graph', type=Path, default=code_path.parents[2]/'01_Knowledge_Graph')
    parser.add_argument('--neo4j-home', required=True, type=Path)
    parser.add_argument('--java-home', type=Path, default=os.environ.get('JAVA_HOME'))
    parser.add_argument('--store', required=True, type=Path,
                        help='New directory for import, or an existing restored store with --verify-existing.')
    parser.add_argument('--verify-existing', action='store_true')
    parser.add_argument('--report', type=Path)
    args = parser.parse_args()
    directory = args.graph.resolve()
    schema = json.loads((directory/'TEIKG_schema.json').read_text(encoding='utf8'))
    verify_files(directory,schema)
    store = args.store.resolve()
    if args.verify_existing:
        if not (store/'data'/'databases'/'neo4j').is_dir():
            raise ValueError('The restored store is missing.')
    else:
        store.mkdir(parents=True,exist_ok=False)
    start_java(args.neo4j_home.resolve(),args.java_home)
    J=jpype.JClass
    paths=J('java.nio.file.Paths')
    cfg=J('org.neo4j.configuration.GraphDatabaseSettings')
    builder=J('org.neo4j.dbms.api.DatabaseManagementServiceBuilder')(paths.get(str(store)))
    builder.setConfig(cfg.pagecache_memory,jpype.JLong(384<<20))
    builder.setConfig(cfg.load_csv_file_url_root,paths.get(str(directory)))
    manager=builder.build()
    try:
        db=manager.database('neo4j')
        if not args.verify_existing:
            for file in ('constraints.cypher','import_graph.cypher'):
                for q in statements(directory/file):
                    print(q.splitlines()[0],flush=True)
                    db.executeTransactionally(q)
        db.executeTransactionally('CALL db.awaitIndexes(300)')
        checks=verify_database(db,directory)
        with db.beginTx() as tx:
            items=tx.execute('CALL dbms.components() YIELD versions RETURN versions[0] AS version')
            version=str(items.next().get('version'))
            items.close()
            tx.commit()
    finally:
        manager.shutdown()
    result={'engine':'Neo4j Community embedded','engine_version':version,'mode':'verify restored store' if args.verify_existing else 'clean CSV import','checks':checks}
    if args.report:
        args.report.write_text(json.dumps(result,indent=2)+'\n',encoding='utf8')
    print(f'{len(checks)} Cypher checks passed on Neo4j {version}.',flush=True)

if __name__=='__main__':
    main()

